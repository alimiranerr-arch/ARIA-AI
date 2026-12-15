"""Explicit, one-use approval gate for proposed in-memory file changes.

This module previews and authorizes exact content only. It never reads or writes
the filesystem, executes source, or commits changes; a trusted host adapter must
perform any approved mutation and verify its result.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from threading import RLock
from typing import Any
from uuid import uuid4

from aria.patch_preview import build_patch_preview


@dataclass(frozen=True)
class _PendingChange:
    transaction_id: str
    digest: str
    changes: dict[str, str]
    status: str


class FileChangeGuard:
    """Process-local approval gate with exact-payload binding and audit events."""

    def __init__(self, *, max_pending: int = 100) -> None:
        if type(max_pending) is not int or not 1 <= max_pending <= 1000:
            raise ValueError("max_pending must be between 1 and 1000")
        self._max_pending = max_pending
        self._pending: dict[str, _PendingChange] = {}
        self._events: list[dict[str, Any]] = []
        self._lock = RLock()

    @staticmethod
    def _validate_path(path: str) -> None:
        if not isinstance(path, str) or not path or path != path.strip() or "\x00" in path:
            raise ValueError("File paths must be non-empty relative paths")
        normalized = path.replace("\\", "/")
        if normalized.startswith("/") or (len(normalized) >= 2 and normalized[1] == ":"):
            raise ValueError("Absolute paths are not allowed")
        parts = normalized.split("/")
        if any(part in ("", ".", "..") for part in parts):
            raise ValueError("File paths cannot contain empty, dot, or parent segments")

    @classmethod
    def _normalize_changes(cls, changes: dict[str, str]) -> dict[str, str]:
        if not isinstance(changes, dict) or not changes:
            raise ValueError("changes must be a non-empty path-to-content mapping")
        normalized: dict[str, str] = {}
        for path, content in changes.items():
            cls._validate_path(path)
            if not isinstance(content, str):
                raise TypeError("Every proposed file content must be a string")
            normalized[path] = content
        return dict(sorted(normalized.items()))

    @staticmethod
    def _digest(changes: dict[str, str]) -> str:
        payload = json.dumps(
            changes, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    def prepare(
        self, files: dict[str, str], changes: dict[str, str]
    ) -> dict[str, Any]:
        """Create a review preview and pending transaction; no file is modified."""
        if not isinstance(files, dict):
            raise TypeError("files must be a dict")
        for path, content in files.items():
            self._validate_path(path)
            if not isinstance(content, str):
                raise TypeError("Existing file contents must be strings")
        proposed = self._normalize_changes(changes)
        preview = build_patch_preview(files, proposed)
        transaction_id = str(uuid4())
        digest = self._digest(proposed)
        with self._lock:
            if len(self._pending) >= self._max_pending:
                raise RuntimeError("Pending file-change capacity has been reached")
            self._pending[transaction_id] = _PendingChange(
                transaction_id, digest, proposed, "awaiting_approval"
            )
            self._events.append({
                "event": "preview_created",
                "transaction_id": transaction_id,
                "payload_sha256": digest,
                "changed_files": list(preview["changed_files"]),
            })
        return {
            "transaction_id": transaction_id,
            "payload_sha256": digest,
            "preview": preview,
            "approval_required": True,
            "files_modified": False,
        }

    def approve(self, transaction_id: str, *, user_confirmed: bool) -> None:
        """Called only by a trusted UI after an explicit user confirmation."""
        if user_confirmed is not True:
            raise PermissionError("Explicit user confirmation is required")
        with self._lock:
            pending = self._pending.get(transaction_id)
            if pending is None or pending.status != "awaiting_approval":
                raise PermissionError("Transaction is missing, expired, or already used")
            self._pending[transaction_id] = _PendingChange(
                pending.transaction_id, pending.digest, pending.changes, "approved"
            )
            self._events.append({
                "event": "user_approved",
                "transaction_id": transaction_id,
                "payload_sha256": pending.digest,
            })

    def consume_approval(self, transaction_id: str, expected_digest: str) -> dict[str, str]:
        """Consume approval once and return the exact content for a trusted adapter."""
        with self._lock:
            pending = self._pending.get(transaction_id)
            if pending is None or pending.status != "approved":
                raise PermissionError("A fresh user approval is required")
            if not isinstance(expected_digest, str) or expected_digest != pending.digest:
                raise PermissionError("Approved content does not match the requested payload")
            self._pending[transaction_id] = _PendingChange(
                pending.transaction_id, pending.digest, pending.changes, "consumed"
            )
            self._events.append({
                "event": "approval_consumed",
                "transaction_id": transaction_id,
                "payload_sha256": pending.digest,
            })
            return dict(pending.changes)

    def record_adapter_result(
        self, transaction_id: str, *, success: bool, observed_digest: str | None = None
    ) -> None:
        """Record a trusted adapter's result; this method does not perform the mutation."""
        if not isinstance(success, bool):
            raise TypeError("success must be a bool")
        with self._lock:
            pending = self._pending.get(transaction_id)
            if pending is None or pending.status != "consumed":
                raise RuntimeError("No consumed approval exists for this transaction")
            if success and observed_digest != pending.digest:
                raise ValueError("Successful adapter result must confirm the approved content digest")
            status = "applied" if success else "failed"
            self._pending[transaction_id] = _PendingChange(
                pending.transaction_id, pending.digest, pending.changes, status
            )
            self._events.append({
                "event": "adapter_result",
                "transaction_id": transaction_id,
                "status": status,
                "payload_sha256": pending.digest,
            })

    def record_compensation(self, transaction_id: str, *, success: bool) -> None:
        """Record whether a trusted adapter successfully compensated an applied change."""
        if not isinstance(success, bool):
            raise TypeError("success must be a bool")
        with self._lock:
            pending = self._pending.get(transaction_id)
            if pending is None or pending.status != "applied":
                raise RuntimeError("Only an applied transaction can be compensated")
            status = "rolled_back" if success else "rollback_failed"
            self._pending[transaction_id] = _PendingChange(
                pending.transaction_id, pending.digest, pending.changes, status
            )
            self._events.append({
                "event": "adapter_compensation",
                "transaction_id": transaction_id,
                "status": status,
                "payload_sha256": pending.digest,
            })

    @property
    def audit_log(self) -> tuple[dict[str, Any], ...]:
        with self._lock:
            return tuple(dict(event) for event in self._events)

    def status(self, transaction_id: str) -> str | None:
        with self._lock:
            pending = self._pending.get(transaction_id)
            return None if pending is None else pending.status
