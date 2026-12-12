"""Score ARIA programming and Blender task answers against a reviewed benchmark.

This evaluator never executes submitted code or controls Blender. Code correctness
and visual results require a separate sandboxed/manual review workflow.
"""
import argparse
import hashlib
import json
import math
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DOMAINS = {"programming", "blender"}
GRADERS = {"exact_match", "required_terms", "manual_rubric"}


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{line_no}: invalid JSON: {exc}") from exc
        if not isinstance(row, dict):
            raise ValueError(f"{path}:{line_no}: each row must be an object")
        rows.append(row)
    return rows


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_cases(cases: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    indexed = {}
    for index, case in enumerate(cases, 1):
        task_id = case.get("task_id")
        domain = case.get("domain")
        grader = case.get("grader")
        skill = case.get("skill")
        prompt = case.get("prompt")
        if not isinstance(task_id, str) or not task_id.strip() or task_id in indexed:
            raise ValueError(f"Benchmark row {index}: task_id must be unique and non-empty")
        if domain not in DOMAINS or grader not in GRADERS:
            raise ValueError(f"Benchmark row {index}: unsupported domain or grader")
        if not isinstance(skill, str) or not skill.strip():
            raise ValueError(f"Benchmark row {index}: skill is required")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError(f"Benchmark row {index}: prompt is required")
        if case.get("review_status") != "accepted" or case.get("benchmark_approved") is not True:
            raise ValueError(f"Benchmark row {index}: case must be human-reviewed and benchmark-approved")
        if grader == "exact_match":
            if not isinstance(case.get("expected_answer"), str):
                raise ValueError(f"Benchmark row {index}: exact_match needs expected_answer")
        elif grader == "required_terms":
            terms = case.get("required_terms")
            if not isinstance(terms, list) or not terms or any(not isinstance(t, str) or not t.strip() for t in terms):
                raise ValueError(f"Benchmark row {index}: required_terms must be non-empty strings")
        else:
            rubric = case.get("rubric")
            if not isinstance(rubric, list) or not rubric:
                raise ValueError(f"Benchmark row {index}: manual_rubric needs rubric criteria")
            for criterion in rubric:
                if not isinstance(criterion, dict) or not isinstance(criterion.get("criterion"), str):
                    raise ValueError(f"Benchmark row {index}: each rubric item needs a criterion")
                maximum = criterion.get("max_score")
                if isinstance(maximum, bool) or not isinstance(maximum, (int, float)) or not math.isfinite(maximum) or maximum <= 0:
                    raise ValueError(f"Benchmark row {index}: rubric max_score must be positive")
        indexed[task_id] = case
    if not indexed:
        raise ValueError("Benchmark contains no approved cases")
    return indexed


def grade(case: dict[str, Any], prediction: dict[str, Any] | None) -> dict[str, Any]:
    if prediction is None:
        return {"status": "missing", "score": 0.0, "maximum": 1.0, "passed": False}
    answer = prediction.get("answer")
    if not isinstance(answer, str):
        raise ValueError(f"Prediction for {case['task_id']} must include a string answer")
    grader = case["grader"]
    if grader == "exact_match":
        passed = answer.strip().casefold() == case["expected_answer"].strip().casefold()
        return {"status": "graded", "score": float(passed), "maximum": 1.0, "passed": passed}
    if grader == "required_terms":
        normalized = answer.casefold()
        terms = case["required_terms"]
        found = [term for term in terms if term.casefold() in normalized]
        score = len(found) / len(terms)
        return {
            "status": "graded", "score": score, "maximum": 1.0,
            "passed": len(found) == len(terms), "matched_terms": found,
            "missing_terms": [term for term in terms if term not in found],
        }

    rubric = case["rubric"]
    maximum = sum(float(item["max_score"]) for item in rubric)
    manual = prediction.get("manual_rubric_scores")
    if not isinstance(manual, dict):
        return {
            "status": "awaiting_manual_review", "score": 0.0,
            "maximum": maximum, "passed": False,
        }
    total = 0.0
    for item in rubric:
        key = item["criterion"]
        value = manual.get(key)
        limit = float(item["max_score"])
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= limit:
            raise ValueError(f"Manual score {key!r} for {case['task_id']} must be between 0 and {limit}")
        total += float(value)
    return {
        "status": "manually_reviewed", "score": total,
        "maximum": maximum, "passed": total >= maximum * 0.8,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--output-json", type=Path, default=Path("reports/skill-benchmark.json"))
    args = parser.parse_args()
    if not args.benchmark.is_file() or not args.predictions.is_file():
        raise SystemExit("Benchmark and predictions files must both exist")

    cases = validate_cases(read_jsonl(args.benchmark))
    predictions = {}
    for index, row in enumerate(read_jsonl(args.predictions), 1):
        task_id = row.get("task_id")
        if not isinstance(task_id, str) or task_id not in cases:
            raise SystemExit(f"Prediction row {index}: unknown task_id")
        if task_id in predictions:
            raise SystemExit(f"Prediction row {index}: duplicate task_id")
        predictions[task_id] = row

    results = []
    aggregates: dict[str, dict[str, Any]] = defaultdict(lambda: {
        "cases": 0, "scored": 0, "score": 0.0, "maximum": 0.0,
        "passed": 0, "awaiting_manual_review": 0, "missing": 0,
    })
    for task_id, case in cases.items():
        result = grade(case, predictions.get(task_id))
        row = {
            "task_id": task_id, "domain": case["domain"], "skill": case["skill"],
            **result,
        }
        results.append(row)
        group = aggregates[case["domain"]]
        group["cases"] += 1
        group["passed"] += int(result["passed"])
        if result["status"] == "missing":
            group["missing"] += 1
        elif result["status"] == "awaiting_manual_review":
            group["awaiting_manual_review"] += 1
        else:
            group["scored"] += 1
            group["score"] += result["score"]
            group["maximum"] += result["maximum"]

    summary = {}
    for domain, group in aggregates.items():
        summary[domain] = {
            **group,
            "score_percent": round(100 * group["score"] / group["maximum"], 2) if group["maximum"] else 0.0,
            "completion_percent": round(100 * (group["cases"] - group["missing"]) / group["cases"], 2),
        }
    report = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "benchmark_sha256": sha256(args.benchmark),
        "predictions_sha256": sha256(args.predictions),
        "case_count": len(cases),
        "prediction_count": len(predictions),
        "domain_summary": summary,
        "results": results,
        "limitations": [
            "This report evaluates only the supplied benchmark cases.",
            "required_terms is a shallow coverage check, not semantic correctness.",
            "Programming code is never executed by this evaluator.",
            "Blender visual output and workflow quality require human review.",
            "A benchmark score is not a general measure of assistant intelligence.",
        ],
    }
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output_json.with_name(args.output_json.name + ".tmp")
    try:
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + chr(10), encoding="utf-8")
        temporary.replace(args.output_json)
    finally:
        if temporary.exists():
            temporary.unlink()
    print(f"Cases: {len(cases)}; predictions: {len(predictions)}")
    for domain, group in summary.items():
        print(f"{domain}: {group['score_percent']}% scored points; {group['completion_percent']}% completed")
    print(f"Report: {args.output_json}")


if __name__ == "__main__":
    main()
