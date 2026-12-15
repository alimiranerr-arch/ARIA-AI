"""Apply approved in-memory file changes with conflict-safe undo and redo.

No filesystem access, shell execution, imports, or commits occur here. Callers
must explicitly approve a transaction and persist returned contents separately.
"""
from __future__ import annotations

from typing import Any


def _validate_mapping(name: str, mapping: dict[str, str]) -> None:
    if not isinstance(mapping, dict):
        raise TypeError(f"{name} must be a dict mapping paths to source strings")
    for path, source in mapping.items():
        if not isinstance(path, str) or not path.strip():
            raise ValueError(f"each {name} path must be a non-empty string")
        normalized = path.replace("\\", "/")
        if normalized.startswith("/") or (len(normalized) > 1 and normalized[1] == ":"):
            raise ValueError(f"absolute paths are not allowed: {path!r}")
        if any(part == ".." for part in normalized.split("/")):
            raise ValueError(f"parent-directory traversal is not allowed: {path!r}")
        if not isinstance(source, str):
            raise TypeError(f"source for {path!r} in {name} must be a string")


def apply_approved_changes(
    files: dict[str, str],
    proposed_changes: dict[str, str],
    *,
    approved: bool = False,
    transaction_id: str,
) -> dict[str, Any]:
    """Return updated in-memory contents and a reversible transaction record."""
    _validate_mapping("files", files)
    _validate_mapping("proposed_changes", proposed_changes)
    if not isinstance(approved, bool):
        raise TypeError("approved must be a bool")
    if not approved:
        raise PermissionError("explicit approval is required before applying changes")
    if not isinstance(transaction_id, str) or not transaction_id.strip():
        raise ValueError("transaction_id must be a non-empty string")

    changed = {
        path: source
        for path, source in proposed_changes.items()
        if files.get(path) != source
    }
    before = {path: files.get(path) for path in changed}
    after = dict(changed)
    updated = dict(files)
    updated.update(changed)

    return {
        "files": updated,
        "transaction": {
            "transaction_id": transaction_id,
            "changed_paths": sorted(changed),
            "before": before,
            "after": after,
            "status": "applied" if changed else "no_op",
            "reversible": True,
            "audit": [{
                "transaction_id": transaction_id,
                "action": "apply",
                "paths": sorted(changed),
            }],
        },
        "files_modified_on_disk": False,
        "execution_performed": False,
    }


def undo_transaction(
    current_files: dict[str, str],
    transaction: dict[str, Any],
) -> dict[str, Any]:
    """Undo a prior transaction only if its applied contents are still present."""
    _validate_mapping("current_files", current_files)
    if not isinstance(transaction, dict):
        raise TypeError("transaction must be a dict")
    if transaction.get("status") != "applied":
        raise ValueError("only an applied transaction can be undone")
    before = transaction.get("before")
    after = transaction.get("after")
    paths = transaction.get("changed_paths")
    if not isinstance(before, dict) or not isinstance(after, dict) or not isinstance(paths, list):
        raise ValueError("transaction record is incomplete")

    conflicts = [
        path for path in paths
        if current_files.get(path) != after.get(path)
    ]
    if conflicts:
        raise RuntimeError(f"undo conflict: files changed since transaction: {sorted(conflicts)}")

    restored = dict(current_files)
    for path in paths:
        original = before[path]
        if original is None:
            restored.pop(path, None)
        else:
            restored[path] = original

    updated_transaction = dict(transaction)
    updated_transaction["status"] = "undone"
    updated_transaction["audit"] = [
        *transaction.get("audit", []),
        {
            "transaction_id": transaction["transaction_id"],
            "action": "undo",
            "paths": sorted(paths),
        },
    ]
    return {
        "files": restored,
        "transaction": updated_transaction,
        "files_modified_on_disk": False,
        "execution_performed": False,
    }


def redo_transaction(
    current_files: dict[str, str],
    transaction: dict[str, Any],
) -> dict[str, Any]:
    """Redo an undone transaction only if original contents are still present."""
    _validate_mapping("current_files", current_files)
    if not isinstance(transaction, dict):
        raise TypeError("transaction must be a dict")
    if transaction.get("status") != "undone":
        raise ValueError("only an undone transaction can be redone")
    before = transaction.get("before")
    after = transaction.get("after")
    paths = transaction.get("changed_paths")
    if not isinstance(before, dict) or not isinstance(after, dict) or not isinstance(paths, list):
        raise ValueError("transaction record is incomplete")

    conflicts = [
        path for path in paths
        if current_files.get(path) != before.get(path)
    ]
    if conflicts:
        raise RuntimeError(f"redo conflict: files changed since undo: {sorted(conflicts)}")

    updated = dict(current_files)
    updated.update({path: after[path] for path in paths})
    updated_transaction = dict(transaction)
    updated_transaction["status"] = "applied"
    updated_transaction["audit"] = [
        *transaction.get("audit", []),
        {
            "transaction_id": transaction["transaction_id"],
            "action": "redo",
            "paths": sorted(paths),
        },
    ]
    return {
        "files": updated,
        "transaction": updated_transaction,
        "files_modified_on_disk": False,
        "execution_performed": False,
    }
