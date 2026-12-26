"""Check literal character offsets in local SQuAD-style JSON or HFL CMRC2018 Parquet."""
import argparse
import hashlib
import json
from pathlib import Path


def questions(path):
    if path.suffix.lower() == ".parquet":
        import pyarrow.parquet as pq

        for batch in pq.ParquetFile(path).iter_batches(columns=["id", "context", "answers"]):
            for row in batch.to_pylist():
                fields = row["answers"]
                starts, texts = fields["answer_start"], fields["text"]
                if len(starts) != len(texts):
                    raise ValueError(f"{row['id']}: unequal offset and text counts")
                yield row["id"], row["context"], zip(starts, texts)
    else:
        with path.open(encoding="utf-8-sig") as source:
            data = json.load(source)
        for article in data["data"]:
            for paragraph in article["paragraphs"]:
                for qa in paragraph["qas"]:
                    answers = [(a["answer_start"], a["text"]) for a in qa["answers"]]
                    yield qa["id"], paragraph["context"], answers


def check(rows):
    counts = dict(questions=0, empty_answers=0, answers=0, negative=0,
                  mismatched=0, affected_questions=0, example_ids=[])
    for qid, context, answers in rows:
        counts["questions"] += 1
        if not isinstance(context, str):
            raise ValueError(f"{qid}: expected a string context")
        empty, affected = True, False
        for start, text in answers:
            if type(start) is not int or not isinstance(text, str) or not text:
                raise ValueError(f"{qid}: expected an integer offset and nonempty answer text")
            empty = False
            counts["answers"] += 1
            if start < 0:
                counts["negative"] += 1
            elif context[start:start + len(text)] != text:
                counts["mismatched"] += 1
            else:
                continue
            affected = True
        if empty:
            counts["empty_answers"] += 1
        if affected:
            counts["affected_questions"] += 1
            if len(counts["example_ids"]) < 5:
                counts["example_ids"].append(qid)
    if not counts["questions"]:
        raise ValueError("no questions found")
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="local .json or .parquet file")
    path = parser.parse_args().input
    try:
        digest = hashlib.sha256()
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        report = check(questions(path))
    except ImportError as exc:
        parser.error(f"install pyarrow to check Parquet files ({exc})")
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(f"cannot read {path.name} in the expected schema ({exc})")
    print(json.dumps(dict(sha256=digest.hexdigest(), **report), ensure_ascii=False))
    return int(report["affected_questions"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
