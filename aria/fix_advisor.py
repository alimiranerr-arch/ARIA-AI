"""Turn pytest failure analysis into prioritized, reviewable repair advice."""
from __future__ import annotations

from typing import Any

from aria.test_result_analyzer import analyze_pytest_output


_PRIORITY = {
    "SyntaxError": 1,
    "IndentationError": 1,
    "ModuleNotFoundError": 2,
    "ImportError": 2,
    "TypeError": 3,
    "AssertionError": 4,
    "KeyError": 4,
    "IndexError": 4,
    "Timeout": 5,
}


def _priority(reason: str) -> tuple[int, str]:
    lowered = reason.lower()
    for error_name, rank in _PRIORITY.items():
        if error_name.lower() in lowered:
            return rank, error_name
    return 6, "Unclassified"


def build_fix_advisor_report(pytest_output: str) -> dict[str, Any]:
    """Build prioritized repair guidance from pytest output; never edits source."""
    analysis = analyze_pytest_output(pytest_output)
    items: list[dict[str, Any]] = []

    for category in ("failures", "collection_or_setup_errors"):
        for finding in analysis[category]:
            rank, error_type = _priority(finding["reason"])
            items.append({
                "node_id": finding["node_id"],
                "category": "test_failure" if category == "failures" else "collection_or_setup_error",
                "error_type": error_type,
                "priority": rank,
                "priority_label": (
                    "critical" if rank == 1 else
                    "high" if rank in (2, 3) else
                    "normal" if rank in (4, 5) else "investigate"
                ),
                "reason": finding["reason"],
                "recommended_steps": finding["suggested_steps"],
                "automatic_patch": None,
                "requires_human_review": True,
            })

    items.sort(key=lambda item: (item["priority"], item["node_id"]))
    return {
        "test_status": analysis["status"],
        "counts": analysis["counts"],
        "repair_items": items,
        "summary": {
            "repair_items": len(items),
            "critical": sum(item["priority_label"] == "critical" for item in items),
            "high": sum(item["priority_label"] == "high" for item in items),
            "manual_review_required": bool(items),
        },
        "next_action": (
            "Review the highest-priority traceback, identify the root cause, then prepare a separate change preview."
            if items else
            "No specific repair item was detected; verify the test output is complete."
        ),
        "source_modified": False,
        "code_executed": False,
        "automatic_patch_applied": False,
        "limitations": [
            "Priority is a heuristic based on error names, not a measure of actual production risk.",
            "The report does not infer a code patch from incomplete traceback data.",
            "Passing tests do not prove correctness or complete coverage.",
        ],
    }
