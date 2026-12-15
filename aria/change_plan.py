"""Preview proposed source changes and estimate their project-wide effects."""
from __future__ import annotations

import difflib
from typing import Any

from aria.change_impact import analyze_change_impact
from aria.project_health import analyze_project_health


def build_change_plan(
    files: dict[str, str],
    proposed_changes: dict[str, str],
) -> dict[str, Any]:
    """Build a non-mutating preview of proposed file contents.

    Existing project mappings are copied; this function never writes files,
    applies patches, runs code, or commits changes.
    """
    if not isinstance(files, dict):
        raise TypeError("files must be a dict mapping paths to source strings")
    if not isinstance(proposed_changes, dict):
        raise TypeError("proposed_changes must be a dict mapping paths to source strings")
    for mapping_name, mapping in (("files", files), ("proposed_changes", proposed_changes)):
        for path, source in mapping.items():
            if not isinstance(path, str) or not path.strip():
                raise ValueError(f"each {mapping_name} path must be a non-empty string")
            if not isinstance(source, str):
                raise TypeError(f"source for {path!r} in {mapping_name} must be a string")

    effective_changes = {
        path: source
        for path, source in proposed_changes.items()
        if files.get(path) != source
    }
    unchanged_paths = sorted(set(proposed_changes) - set(effective_changes))
    updated_files = dict(files)
    updated_files.update(effective_changes)

    diffs: dict[str, str] = {}
    for path, new_source in sorted(effective_changes.items()):
        old_source = files.get(path, "")
        diff_lines = difflib.unified_diff(
            old_source.splitlines(keepends=True),
            new_source.splitlines(keepends=True),
            fromfile=f"a/{path}" if path in files else "/dev/null",
            tofile=f"b/{path}",
        )
        diffs[path] = "".join(diff_lines)

    before_health = analyze_project_health(files)
    after_health = analyze_project_health(updated_files)
    before_issues = {
        (item["kind"], item["file"], item["rule_id"], item["message"])
        for item in before_health["issues"]
    }
    after_issues = {
        (item["kind"], item["file"], item["rule_id"], item["message"])
        for item in after_health["issues"]
    }
    added_issues = sorted(after_issues - before_issues, key=lambda item: tuple(str(v) for v in item))
    resolved_issues = sorted(before_issues - after_issues, key=lambda item: tuple(str(v) for v in item))

    impact = analyze_change_impact(files, list(effective_changes))
    return {
        "changed_files": sorted(effective_changes),
        "unchanged_proposals": unchanged_paths,
        "diffs": diffs,
        "impact": impact,
        "health_before": before_health["summary"],
        "health_after": after_health["summary"],
        "new_issues": [
            {"kind": item[0], "file": item[1], "rule_id": item[2], "message": item[3]}
            for item in added_issues
        ],
        "resolved_issues": [
            {"kind": item[0], "file": item[1], "rule_id": item[2], "message": item[3]}
            for item in resolved_issues
        ],
        "preview_only": True,
        "files_modified": False,
        "execution_performed": False,
        "limitations": [
            "The preview does not write files, apply patches, execute tests, or commit changes.",
            "Impact and health comparisons use the current static analyzers and their documented scope.",
            "New or changed runtime behavior cannot be confirmed without a separate test run.",
        ],
    }
