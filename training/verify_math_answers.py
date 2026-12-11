"""Heuristically compare each solution's final numeric mention with its answer.

This is NOT a proof of mathematical correctness. It only catches some obvious
answer/solution mismatches and always leaves human review required.
"""
import argparse
import json
import math
import re
from pathlib import Path

NUMBER = re.compile(
    r"(?<![\\w])[-+]?\\d{1,3}(?:[ .]\\d{3})+(?:,\\d+)?"
    r"|(?<![\\w])[-+]?\\d+(?:[,.]\\d+)?"
)


def parse_turkish_number(value: str) -> float:
    value = value.strip().replace(" ", "")
    if "," in value and "." in value:
        value = value.replace(".", "").replace(",", ".")
    elif "," in value:
        value = value.replace(",", ".")
    elif "." in value and re.fullmatch(r"[-+]?\\d{1,3}(?:\\.\\d{3})+", value):
        value = value.replace(".", "")
    return float(value)


def inspect_answers(path: Path) -> dict:
    checked = 0
    matches = 0
    mismatches = []
    missing_numeric_mention = []

    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        tokens = NUMBER.findall(str(row["solution"]))
        if not tokens:
            missing_numeric_mention.append(line_number)
            continue
        checked += 1
        try:
            final_value = parse_turkish_number(tokens[-1])
            expected = float(row["answer"])
        except (TypeError, ValueError):
            missing_numeric_mention.append(line_number)
            continue

        if math.isclose(final_value, expected, rel_tol=1e-9, abs_tol=1e-9):
            matches += 1
        else:
            mismatches.append({
                "line": line_number,
                "last_numeric_mention": tokens[-1],
                "answer": row["answer"],
            })

    return {
        "records_checked": checked,
        "last_numeric_mention_matches_answer": matches,
        "last_numeric_mention_mismatches": mismatches,
        "missing_or_unparseable_numeric_mention_lines": missing_numeric_mention,
        "human_math_review_required": True,
        "training_approval": False,
        "warning": (
            "A matching final numeric mention does not prove the reasoning or "
            "answer is mathematically correct. This heuristic does not evaluate "
            "the problem statement, units, or intermediate steps."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--report", type=Path, default=Path("math-answer-check.json"))
    args = parser.parse_args()
    if not args.input.is_file():
        raise SystemExit(f"Dataset file not found: {args.input}")
    report = inspect_answers(args.input)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("Human mathematical review is still required; no training approval granted.")


if __name__ == "__main__":
    main()
