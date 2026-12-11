"""One-use, action-bound approvals for ARIA Agent Mode.

Only a trusted authenticated application backend may issue tokens after a
user-facing confirmation. Never expose issue_approval as a model-callable tool.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import secrets
from threading import RLock
from time import monotonic
from typing import Callable, Mapping

from aria.agent_kernel import TaskContext


@dataclass(frozen=True)
class _Approval:
    task_id: str
    step_id: str
    tool_name: str
    arguments_digest: str
    authenticated_user_id: str


class AgentApprovalManager:
    """In-memory approval vault bound to one task, step, payload, and user."""

    def __init__(
        self,
        *,
        approval_ttl_seconds: float = 300,
        max_pending_approvals: int = 1000,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        if isinstance(approval_ttl_seconds, bool) or not isinstance(approval_ttl_seconds, (int, float)) or not 0 < approval_ttl_seconds <= 3600:
            raise ValueError("Approval TTL must be greater than 0 and at most 3600 seconds")
        if isinstance(max_pending_approvals, bool) or not isinstance(max_pending_approvals, int) or max_pending_approvals < 1:
            raise ValueError("Maximum pending approvals must be a positive integer")
        if not callable(clock):
            raise ValueError("A monotonic clock callable is required")
        self._ttl = float(approval_ttl_seconds)
        self._capacity = max_pending_approvals
        self._clock = clock
        self._pending: dict[str, tuple[_Approval, float]] = {}
        self._lock = RLock()

    @staticmethod
    def _user_id(value: str) -> str:
        if not isinstance(value, str) or not value or value != value.strip() or len(value) > 256:
            raise ValueError("A trusted authenticated user ID is required")
        return value

    @staticmethod
    def _step_fields(step: object) -> tuple[str, str, str]:
        step_id = getattr(step, "step_id", None)
        tool_name = getattr(step, "tool_name", None)
        arguments = getattr(step, "arguments", None)
        if not isinstance(step_id, str) or not step_id or len(step_id) > 64:
            raise ValueError("A valid plan step is required")
        if not isinstance(tool_name, str) or not tool_name or len(tool_name) > 128:
            raise ValueError("A valid tool name is required")
        if not isinstance(arguments, Mapping):
            raise ValueError("Step arguments must be a mapping")

        nodes = 0

        def normalize(value: object, depth: int = 0) -> object:
            nonlocal nodes
            nodes += 1
            if nodes > 1024 or depth > 8:
                raise ValueError("Step arguments exceed structural limits")
            if value is None or type(value) in (bool, int, str):
                return value
            if type(value) is float:
                if value != value or value in (float("inf"), float("-inf")):
                    raise ValueError("Non-finite numbers are not allowed")
                return value
            if isinstance(value, Mapping):
                if len(value) > 256 or any(not isinstance(key, str) for key in value):
                    raise ValueError("Argument objects require bounded string keys")
                return {key: normalize(child, depth + 1) for key, child in value.items()}
            if isinstance(value, (list, tuple)):
                if len(value) > 256:
                    raise ValueError("Argument arrays are too large")
                return [normalize(child, depth + 1) for child in value]
            raise ValueError("Step arguments must contain only JSON-compatible values")

        try:
            normalized = normalize(arguments)
            encoded = json.dumps(
                normalized, ensure_ascii=False, allow_nan=False,
                sort_keys=True, separators=(",", ":"),
            ).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise ValueError("Step arguments must be finite JSON data") from exc
        if len(encoded) > 16_384:
            raise ValueError("Step arguments exceed the approval payload limit")
        return step_id, tool_name, hashlib.sha256(encoded).hexdigest()

    def _prune(self, now: float) -> None:
        expired = [token for token, (_, expiry) in self._pending.items() if expiry <= now]
        for token in expired:
            self._pending.pop(token, None)

    def issue_approval(
        self, context: TaskContext, step: object, *, authenticated_user_id: str
    ) -> str:
        """Issue only after trusted UI confirmation and server-side authentication."""
        if not isinstance(context, TaskContext):
            raise TypeError("context must be a TaskContext")
        step_id, tool_name, digest = self._step_fields(step)
        approval = _Approval(
            context.task_id, step_id, tool_name, digest,
            self._user_id(authenticated_user_id),
        )
        with self._lock:
            now = self._clock()
            self._prune(now)
            if len(self._pending) >= self._capacity:
                raise RuntimeError("Pending approval capacity has been reached")
            token = secrets.token_urlsafe(32)
            self._pending[token] = (approval, now + self._ttl)
            return token

    def consume_approval(
        self, token: str, context: TaskContext, step: object, *,
        authenticated_user_id: str,
    ) -> None:
        """Consume once; mismatched and expired tokens cannot be retried."""
        if not isinstance(token, str) or not token:
            raise PermissionError("A fresh, exact approval is required")
        if not isinstance(context, TaskContext):
            raise TypeError("context must be a TaskContext")
        step_id, tool_name, digest = self._step_fields(step)
        with self._lock:
            pending = self._pending.pop(token, None)
        if pending is None:
            raise PermissionError("A fresh, exact approval is required")
        approval, expiry = pending
        if expiry <= self._clock():
            raise PermissionError("Approval expired; confirm the action again")
        requested = _Approval(
            context.task_id, step_id, tool_name, digest,
            self._user_id(authenticated_user_id),
        )
        if approval != requested:
            raise PermissionError("Approval does not match this exact task, step, payload, and user")
