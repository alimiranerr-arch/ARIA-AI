"""Preflight optimistic-concurrency checks for approved file changes.

This is a pure in-memory planner: it never reads or writes the filesystem.
A future trusted host adapter can use its result immediately before atomic writes.
"""
from __future__ import annotations

import hashlib
from typing import Any


def _canonical_path(path: str) -> str:
    if not isinstance(path, str) or not path or path != path.strip() or "\x00" in path:
        raise ValueError("Paths must be non-empty relative paths")
    normalized = path.replace("\\", "/")
    if normalized.startswith("/") or (len(normalized) > 1 and normalized[1] == ":"):
        raise ValueError("Absolute paths are not allowed")
    if any(part in ("", ".", "..") for part in normalized.split("/")):
        raise ValueError("Unsafe path segment")
    return normalized


def _canonicalize_mapping(mapping: dict, *, contents: bool) -> dict:
    canonical = {}
    for path, value in mapping.items():
        key = _canonical_path(path)
        if key in canonical:
            raise ValueError("Multiple path spellings refer to the same file")
        if contents and not isinstance(value, str):
            raise TypeError("All file contents must be strings")
        canonical[key] = value
    return canonical


def _reject_cross_mapping_aliases(*mappings: dict) -> None:
    """Reject different raw spellings for one canonical path across inputs."""
    spellings: dict[str, str] = {}
    for mapping in mappings:
        for raw_path in mapping:
            canonical = _canonical_path(raw_path)
            previous = spellings.get(canonical)
            if previous is not None and previous != raw_path:
                raise ValueError("Different path spellings refer to the same file")
            spellings[canonical] = raw_path


def content_sha256(content: str) -> str:
    if not isinstance(content, str):
        raise TypeError("content must be a string")
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def build_file_change_preflight(
    current_files: dict[str, str],
    proposed_changes: dict[str, str],
    expected_sha256: dict[str, str | None],
) -> dict[str, Any]:
    """Return conflicts and a write plan without mutating any input."""
    if not isinstance(current_files, dict) or not isinstance(proposed_changes, dict):
        raise TypeError("current_files and proposed_changes must be dictionaries")
    if not isinstance(expected_sha256, dict):
        raise TypeError("expected_sha256 must be a dictionary")
    if not proposed_changes:
        raise ValueError("proposed_changes must not be empty")

    _reject_cross_mapping_aliases(current_files, proposed_changes, expected_sha256)
    current = _canonicalize_mapping(current_files, contents=True)
    proposed = _canonicalize_mapping(proposed_changes, contents=True)
    expected = _canonicalize_mapping(expected_sha256, contents=False)
    for digest in expected.values():
        if digest is not None and (
            not isinstance(digest, str) or len(digest) != 64
            or any(ch not in "0123456789abcdef" for ch in digest)
        ):
            raise ValueError("Expected digests must be lowercase SHA-256 hex or None")

    conflicts: list[dict[str, str]] = []
    plan: list[dict[str, Any]] = []
    for path, new_content in sorted(proposed.items()):
        if path not in expected:
            conflicts.append({"path": path, "reason": "missing_expected_digest"})
            continue
        exists = path in current
        expected_digest = expected[path]
        if expected_digest is None:
            if exists:
                conflicts.append({"path": path, "reason": "file_already_exists"})
                continue
            old_content = None
        else:
            if not exists:
                conflicts.append({"path": path, "reason": "file_missing"})
                continue
            old_content = current[path]
            if content_sha256(old_content) != expected_digest:
                conflicts.append({"path": path, "reason": "content_changed"})
                continue
        plan.append({
            "path": path,
            "old_content": old_content,
            "new_content": new_content,
            "new_sha256": content_sha256(new_content),
        })

    return {
        "safe_to_apply": not conflicts and len(plan) == len(proposed),
        "conflicts": conflicts,
        "plan": plan if not conflicts else [],
        "files_checked": len(proposed),
        "files_planned": len(plan) if not conflicts else 0,
        "filesystem_modified": False,
    }
