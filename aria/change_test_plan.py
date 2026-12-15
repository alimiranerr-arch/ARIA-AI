"""Create a reviewable test plan for proposed Python source changes.

This module only analyzes source text and generates pytest scaffolds. It never
imports or executes project code and never writes generated files.
"""
from __future__ import annotations

from typing import Any

from aria.change_plan import build_change_plan
from aria.pytest_generator import generate_pytest_scaffold


def build_change_test_plan(
    files: dict[str, str],
    proposed_changes: dict[str, str],
) -> dict[str, Any]:
    """Plan tests for changed Python files without executing or mutating code."""
    change_plan = build_change_plan(files, proposed_changes)
    entries: list[dict[str, Any]] = []

    for path in change_plan["changed_files"]:
        if not path.lower().endswith(".py"):
            continue
        scaffold = generate_pytest_scaffold(proposed_changes[path])
        entries.append({
            "file": path,
            "status": "ready_for_review" if scaffold["valid_syntax"] else "syntax_error",
            "valid_syntax": scaffold["valid_syntax"],
            "syntax_error": scaffold.get("syntax_error"),
            "test_count": scaffold["test_count"],
            "generated_code": scaffold["generated_code"],
            "execution_performed": False,
        })

    invalid_files = [item["file"] for item in entries if not item["valid_syntax"]]
    total_tests = sum(item["test_count"] for item in entries)
    return {
        "changed_python_files": [item["file"] for item in entries],
        "files_requiring_syntax_fixes": invalid_files,
        "files_without_python_tests": [
            path for path in change_plan["changed_files"]
            if not path.lower().endswith(".py")
        ],
        "file_plans": entries,
        "summary": {
            "python_files": len(entries),
            "syntax_error_files": len(invalid_files),
            "proposed_test_cases": total_tests,
            "manual_review_required": bool(entries),
        },
        "preview_only": True,
        "files_modified": False,
        "execution_performed": False,
        "limitations": [
            "Generated pytest code is a scaffold; imports, inputs, and assertions need developer review.",
            "Static suggestions cannot prove runtime correctness or complete test coverage.",
            "No project code or generated test code is executed or written to disk.",
        ],
    }
