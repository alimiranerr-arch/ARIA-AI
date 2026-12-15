"""Build a review-only patch preview and attach static test planning."""
from __future__ import annotations

from typing import Any

from aria.change_plan import build_change_plan
from aria.change_test_plan import build_change_test_plan


def build_patch_preview(
    files: dict[str, str],
    candidate_changes: dict[str, str],
) -> dict[str, Any]:
    """Preview candidate replacements without applying, executing, or committing.

    Candidate source must be supplied by a caller or human reviewer. This
    function does not invent patches from error messages.
    """
    plan = build_change_plan(files, candidate_changes)
    test_plan = build_change_test_plan(files, candidate_changes)

    changed = plan["changed_files"]
    new_issues = plan["new_issues"]
    syntax_errors = test_plan["files_requiring_syntax_fixes"]
    risk_level = (
        "high" if syntax_errors or new_issues else
        "review" if changed else
        "none"
    )

    return {
        "status": "candidate_changes_ready_for_review" if changed else "no_effective_changes",
        "changed_files": changed,
        "diffs": plan["diffs"],
        "affected_files": plan["impact"]["affected_files"],
        "unknown_paths": plan["impact"].get("unknown_paths", []),
        "health_before": plan["health_before"],
        "health_after": plan["health_after"],
        "new_static_issues": new_issues,
        "resolved_static_issues": plan["resolved_issues"],
        "test_plan": test_plan,
        "risk_level": risk_level,
        "review_checklist": [
            "Confirm each candidate change matches the intended behavior.",
            "Inspect affected files and dependency impact.",
            "Review generated test scaffolds and fill in expected assertions.",
            "Run the project's approved test suite in a controlled environment before merging.",
        ] if changed else [],
        "candidate_source_supplied_by_caller": True,
        "files_modified": False,
        "tests_executed": False,
        "patch_applied": False,
        "commit_created": False,
        "limitations": [
            "This is a diff and static-analysis preview, not an automatically generated repair.",
            "Runtime behavior and test outcomes are unknown until tests are run separately.",
            "Risk level is a conservative heuristic, not a security or correctness guarantee.",
        ],
    }
