"""Preflight optimistic-concurrency checks for approved file changes.

This is a pure in-memory planner: it never reads or writes the filesystem.
A future trusted host adapter can use its result immediately before atomic writes.
"""
from __future__ import annotations

import hashlib
from typing import Any


def _validate_relative_path(path: str) -> None:
    if not isinstance(path, str) or not path or path != path.strip() or "\\x00" in path:
        raise ValueError("Paths must be non-empty relative paths")
    normalized = path.replace("\\\\", "/")
    if normalized.startswith("/") or (len(normalized) > 1 and normalized[1] == ":"):
        raise ValueError("Absolute paths are not allowed")
    if any(part in ("", ".", "..") for part in normalized.split("/")):
        raise ValueError("Unsafe path segment")


def content_sha256(content: str) -> str:
    if not isinstance(content, str):
        raise TypeError("content must be a string")
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def build_file_change_preflight(
    current_files: dict[str, str],
    proposed_changes: dict[str, str],
    expected_sha256: dict[str, str | None],
) -> dict[str, Any]:
    """Return conflicts and a write plan without mutating any input.

    For each changed path, expected_sha256 must contain the observed baseline
    digest, or None when the file is expected not to exist.
    """
    if not isinstance(current_files, dict) or not isinstance(proposed_changes, dict):
        raise TypeError("current_files and proposed_changes must be dictionaries")
    if not isinstance(expected_sha256, dict):
        raise TypeError("expected_sha256 must be a dictionary")
    if not proposed_changes:
        raise ValueError("proposed_changes must not be empty")

    for mapping in (current_files, proposed_changes):
        for path, content in mapping.items():
            _validate_relative_path(path)
            if not isinstance(content, str):
                raise TypeError("All file contents must be strings")
    for path, digest in expected_sha256.items():
        _validate_relative_path(path)
        if digest is not None and (
            not isinstance(digest, str) or len(digest) != 64
            or any(ch not in "0123456789abcdef" for ch in digest)
        ):
            raise ValueError("Expected digests must be lowercase SHA-256 hex or None")

    conflicts: list[dict[str, str]] = []
    plan: list[dict[str, Any]] = []
    for path, new_content in sorted(proposed_changes.items()):
        if path not in expected_sha256:
            conflicts.append({"path": path, "reason": "missing_expected_digest"})
            continue
        exists = path in current_files
        expected = expected_sha256[path]
        if expected is None:
            if exists:
                conflicts.append({"path": path, "reason": "file_already_exists"})
                continue
            old_content = None
        else:
            if not exists:
                conflicts.append({"path": path, "reason": "file_missing"})
                continue
            old_content = current_files[path]
            if content_sha256(old_content) != expected:
                conflicts.append({"path": path, "reason": "content_changed"})
                continue
        plan.append({
            "path": path,
            "old_content": old_content,
            "new_content": new_content,
            "new_sha256": content_sha256(new_content),
        })

    return {
        "safe_to_apply": not conflicts and len(plan) == len(proposed_changes),
        "conflicts": conflicts,
        "plan": plan if not conflicts else [],
        "files_checked": len(proposed_changes),
        "files_planned": len(plan) if not conflicts else 0,
        "filesystem_modified": False,
    }
