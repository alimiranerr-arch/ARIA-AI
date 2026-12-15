"""Aggregate static findings into a concise project health report."""
from __future__ import annotations

from typing import Any

from aria.project_analyzer import analyze_project_files


def analyze_project_health(files: dict[str, str]) -> dict[str, Any]:
    """Build a project-wide issue summary without executing or compiling source."""
    analysis = analyze_project_files(files)
    issues: list[dict[str, Any]] = []

    for path, result in analysis["files"].items():
        review = result.get("review") or {}
        for finding in review.get("findings", []):
            issues.append({
                "kind": "code_review",
                "severity": finding["severity"],
                "file": path,
                "line": finding["line"],
                "rule_id": finding["rule_id"],
                "message": finding["message"],
            })

        python_ast = result.get("python_ast")
        if python_ast and not python_ast.get("valid_syntax", True):
            error = python_ast.get("syntax_error") or {}
            issues.append({
                "kind": "syntax_error",
                "severity": "error",
                "file": path,
                "line": error.get("line"),
                "rule_id": "PY-SYNTAX",
                "message": error.get("message", "Invalid Python syntax."),
            })

    for unresolved in analysis["unresolved_local_imports"]:
        issues.append({
            "kind": "unresolved_local_import",
            "severity": "warning",
            "file": unresolved["source"],
            "line": None,
            "rule_id": "IMPORT-UNRESOLVED",
            "message": f"Could not resolve local import: {unresolved['import']}",
        })

    for group in analysis["circular_dependencies"]:
        joined = ", ".join(group)
        issues.append({
            "kind": "circular_dependency",
            "severity": "warning",
            "file": None,
            "files": group,
            "line": None,
            "rule_id": "IMPORT-CYCLE",
            "message": f"Circular dependency group: {joined}",
        })

    severity_order = {"error": 0, "warning": 1, "info": 2}
    issues.sort(key=lambda item: (
        severity_order.get(item["severity"], 3),
        item["file"] or "",
        item["line"] or 0,
        item["rule_id"],
    ))
    summary = {
        "file_count": analysis["file_count"],
        "files_with_issues": len({
            issue["file"] for issue in issues if issue["file"] is not None
        }),
        "issue_count": len(issues),
        "error_count": sum(issue["severity"] == "error" for issue in issues),
        "warning_count": sum(issue["severity"] == "warning" for issue in issues),
        "info_count": sum(issue["severity"] == "info" for issue in issues),
        "circular_dependency_group_count": len(analysis["circular_dependencies"]),
        "unresolved_local_import_count": len(analysis["unresolved_local_imports"]),
    }
    return {
        "summary": summary,
        "issues": issues,
        "analysis": analysis,
        "execution_performed": False,
        "limitations": [
            "Static inspection only; project files were not executed or compiled.",
            "Findings depend on the current language detectors and review heuristics.",
            "Only absolute Python imports are mapped; relative and dynamic imports are not resolved.",
        ],
    }
