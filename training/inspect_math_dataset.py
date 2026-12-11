"""Audit a JSONL export of Bilge-Tiny-MathQs without approving it for training.

Expected fields: problem, solution, answer. This tool checks structure and
surface-level duplicates only; it cannot verify mathematical correctness,
license compatibility, or training permission.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path


def normalize_question(value: str) -> str:
    return re.sub(r"\\s+", " ", value).strip().casefold()


def inspect_jsonl(path: Path) -> dict:
    total = 0
    valid = 0
    malformed = 0
    missing_fields = 0
    blank_fields = 0
    duplicate_questions = 0
    seen_questions = set()
    answer_types = {}

    for line_number, line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        if not line.strip():
            continue
        total += 1
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            malformed += 1
            continue
        if not isinstance(record, dict):
            malformed += 1
            continue

        required = ("problem", "solution", "answer")
        if any(field not in record for field in required):
            missing_fields += 1
            continue
        if any(
            not isinstance(record[field], (str, int, float))
            or not str(record[field]).strip()
            for field in required
        ):
            blank_fields += 1
            continue

        valid += 1
        question = normalize_question(str(record["problem"]))
        digest = hashlib.sha256(question.encode("utf-8")).hexdigest()
        if digest in seen_questions:
            duplicate_questions += 1
        else:
            seen_questions.add(digest)

        answer_type = type(record["answer"]).__name__
        answer_types[answer_type] = answer_types.get(answer_type, 0) + 1

    return {
        "input": str(path),
        "records": total,
        "structurally_valid": valid,
        "malformed_json_or_non_object": malformed,
        "missing_required_fields": missing_fields,
        "blank_or_invalid_required_fields": blank_fields,
        "duplicate_questions_after_whitespace_and_case_normalization": duplicate_questions,
        "unique_questions": len(seen_questions),
        "answer_value_types": dict(sorted(answer_types.items())),
        "training_approval": False,
        "limitations": [
            "Does not verify mathematical correctness.",
            "Does not review Turkish language quality or grade-level suitability.",
            "Does not establish dataset license or upstream training permission.",
            "Does not detect paraphrases or semantic duplicates.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="JSONL dataset export")
    parser.add_argument("--report", type=Path, default=Path("math-audit-report.json"))
    args = parser.parse_args()
    if not args.input.is_file():
        raise SystemExit(f"Dataset file not found: {args.input}")

    report = inspect_jsonl(args.input)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\\n",
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"Audit report saved to: {args.report}")
    print("No training approval was granted.")


if __name__ == "__main__":
    main()
