"""Small, fail-closed orchestration primitives for ARIA Agent Mode.

This is a kernel foundation, not an autonomous agent or a sandbox. Only trusted
application code may register handlers; model output is never executed as code.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
import json
import math
from enum import Enum
from threading import Event, RLock
from time import time
from typing import Any, Callable, Mapping
from types import MappingProxyType
from uuid import uuid4

from aria.security_center import SecurityCenter, SecurityPolicyDenied


class PermissionTier(str, Enum):
    READ_ONLY = "read_only"
    WORKSPACE = "workspace"
    EXTERNAL = "external"


class TaskStatus(str, Enum):
    CREATED = "created"
    RUNNING = "running"
    WAITING_APPROVAL = "waiting_approval"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    WAITING_USER = "waiting_user"
    PAUSED = "paused"
    EMERGENCY_STOPPED = "emergency_stopped"


class ApprovalRequired(PermissionError):
    """Raised when a tool would cause an external side effect."""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    handler: Callable[[Mapping[str, Any]], Any]
    permission: PermissionTier
    description: str = ""
    argument_types: Mapping[str, type] = field(default_factory=dict)
    required_arguments: tuple[str, ...] = ()
    max_argument_bytes: int = 16_384
    max_result_bytes: int = 65_536
    cancel_handler: Callable[[], None] | None = None


@dataclass(frozen=True)
class AgentEvent:
    sequence: int
    timestamp: float
    kind: str
    detail: Mapping[str, Any] = field(default_factory=dict)


class TaskContext:
    """Bounded, thread-safe event log and cooperative cancellation flag."""

    def __init__(self, task_id: str | None = None, max_events: int = 2000) -> None:
        if isinstance(max_events, bool) or not isinstance(max_events, int) or max_events < 1:
            raise ValueError("max_events must be a positive integer")
        self.task_id = task_id or str(uuid4())
        self.status = TaskStatus.CREATED
        self._cancel = Event()
        self._lock = RLock()
        self._events: list[AgentEvent] = []
        self._max_events = max_events
        self._sequence = 0
        self._cancel_callbacks: dict[int, Callable[[], None]] = {}
        self._next_cancel_callback = 0
        self.record("task_created", {"task_id": self.task_id})

    def record(self, kind: str, detail: Mapping[str, Any] | None = None) -> AgentEvent:
        if not isinstance(kind, str) or not kind.strip():
            raise ValueError("Event kind must be a non-empty string")
        with self._lock:
            self._sequence += 1
            event = AgentEvent(self._sequence, time(), kind, dict(detail or {}))
            self._events.append(event)
            if len(self._events) > self._max_events:
                del self._events[: len(self._events) - self._max_events]
            return event

    @property
    def events(self) -> tuple[AgentEvent, ...]:
        with self._lock:
            return tuple(self._events)

    def add_cancel_callback(self, callback: Callable[[], None]) -> int | None:
        """Register a trusted cooperative stop hook; invoke immediately if already cancelled."""
        if not callable(callback):
            raise TypeError("cancel callback must be callable")
        with self._lock:
            if self._cancel.is_set():
                callback_id = None
            else:
                self._next_cancel_callback += 1
                callback_id = self._next_cancel_callback
                self._cancel_callbacks[callback_id] = callback
                return callback_id
        try:
            callback()
        except Exception as exc:
            self.record("cancel_callback_failed", {"error_type": type(exc).__name__})
        return None

    def remove_cancel_callback(self, callback_id: int | None) -> None:
        if callback_id is None:
            return
        with self._lock:
            self._cancel_callbacks.pop(callback_id, None)

    def cancel(self) -> None:
        self._cancel.set()
        with self._lock:
            if self.status not in {TaskStatus.SUCCEEDED, TaskStatus.FAILED, TaskStatus.CANCELLED}:
                self.status = TaskStatus.CANCELLED
            callbacks = tuple(self._cancel_callbacks.values())
            self._cancel_callbacks.clear()
        self.record("task_cancelled")
        for callback in callbacks:
            try:
                callback()
            except Exception as exc:
                self.record("cancel_callback_failed", {"error_type": type(exc).__name__})

    def raise_if_cancelled(self) -> None:
        if self._cancel.is_set():
            raise RuntimeError("Task was cancelled")


def _bounded_json_value(
    value: Any,
    *,
    max_bytes: int,
    max_depth: int = 8,
    max_items: int = 256,
    max_string_chars: int = 8192,
) -> Any:
    """Copy JSON data into bounded built-ins; reject opaque or oversized values."""
    nodes = 0

    def visit(item: Any, depth: int) -> Any:
        nonlocal nodes
        nodes += 1
        if nodes > max_items * 4:
            raise ValueError("Tool payload contains too many values")
        if depth > max_depth:
            raise ValueError("Tool payload is nested too deeply")
        if item is None or type(item) in (bool, int):
            return item
        if type(item) is float:
            if not math.isfinite(item):
                raise ValueError("Tool payload contains a non-finite number")
            return item
        if isinstance(item, str):
            if len(item) > max_string_chars:
                raise ValueError("Tool payload contains an oversized string")
            return item
        if isinstance(item, Mapping):
            if len(item) > max_items:
                raise ValueError("Tool payload object has too many fields")
            copied = {}
            for key, child in item.items():
                if not isinstance(key, str) or len(key) > 256:
                    raise TypeError("Tool payload object keys must be short strings")
                copied[key] = visit(child, depth + 1)
            return copied
        if isinstance(item, (list, tuple)):
            if len(item) > max_items:
                raise ValueError("Tool payload array has too many items")
            return [visit(child, depth + 1) for child in item]
        raise TypeError("Tool payload must contain only JSON-compatible values")

    copied = visit(value, 0)
    encoded = json.dumps(copied, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    if len(encoded) > max_bytes:
        raise ValueError("Tool payload exceeds its byte limit")
    return copied


class ToolRegistry:
    """Explicit allowlist of trusted handlers with permission-tier enforcement."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}
        self._lock = RLock()

    def register(self, spec: ToolSpec) -> None:
        if not isinstance(spec, ToolSpec):
            raise ValueError("A ToolSpec is required")
        if (
            not isinstance(spec.name, str)
            or not spec.name
            or len(spec.name) > 64
            or not spec.name[0].islower()
            or any(ch not in "abcdefghijklmnopqrstuvwxyz0123456789_.-" for ch in spec.name)
            or not callable(spec.handler)
        ):
            raise ValueError("Tool name or trusted handler is invalid")
        if spec.cancel_handler is not None and not callable(spec.cancel_handler):
            raise ValueError("cancel_handler must be callable when provided")
        if not isinstance(spec.permission, PermissionTier):
            raise ValueError("Tool permission must be a PermissionTier")
        if not isinstance(spec.description, str) or len(spec.description) > 512:
            raise ValueError("Tool description must be a string of at most 512 characters")
        if not isinstance(spec.argument_types, Mapping) or any(
            not isinstance(key, str) or not key or not isinstance(value, type)
            for key, value in spec.argument_types.items()
        ):
            raise ValueError("argument_types must map non-empty names to Python types")
        if not isinstance(spec.required_arguments, tuple) or any(
            not isinstance(key, str) or not key for key in spec.required_arguments
        ):
            raise ValueError("required_arguments must be a tuple of non-empty names")
        if len(set(spec.required_arguments)) != len(spec.required_arguments):
            raise ValueError("required_arguments cannot contain duplicates")
        for limit_name in ("max_argument_bytes", "max_result_bytes"):
            limit = getattr(spec, limit_name)
            if type(limit) is not int or not 1 <= limit <= 1_048_576:
                raise ValueError(f"{limit_name} must be between 1 and 1048576")
        if not set(spec.required_arguments).issubset(spec.argument_types):
            raise ValueError("Every required argument must have a declared type")
        # Snapshot the schema so caller-owned dictionaries cannot mutate a
        # registered tool's validation contract after registration.
        frozen_spec = replace(
            spec,
            argument_types=MappingProxyType(dict(spec.argument_types)),
            required_arguments=tuple(spec.required_arguments),
        )
        with self._lock:
            if frozen_spec.name in self._tools:
                raise ValueError(f"Tool already registered: {frozen_spec.name}")
            self._tools[frozen_spec.name] = frozen_spec

    def describe(self) -> tuple[tuple[str, str, str], ...]:
        with self._lock:
            return tuple(
                (item.name, item.permission.value, item.description)
                for item in sorted(self._tools.values(), key=lambda tool: tool.name)
            )

    def invoke(
        self,
        name: str,
        arguments: Mapping[str, Any],
        context: TaskContext,
        *,
        external_approval: bool = False,
    ) -> Any:
        if not isinstance(arguments, Mapping):
            raise TypeError("Tool arguments must be a mapping")
        with self._lock:
            spec = self._tools.get(name)
        if spec is None:
            raise PermissionError("Tool is not registered")
        context.raise_if_cancelled()
        arguments = _bounded_json_value(arguments, max_bytes=spec.max_argument_bytes)
        if not isinstance(arguments, dict):
            raise TypeError("Tool arguments must be a JSON object")
        if spec.argument_types:
            unknown = set(arguments) - set(spec.argument_types)
            missing = set(spec.required_arguments) - set(arguments)
            if unknown:
                raise ValueError("Tool arguments contain undeclared fields")
            if missing:
                raise ValueError("Tool arguments are missing required fields")
            for key, value in arguments.items():
                if type(value) is not spec.argument_types[key]:
                    raise TypeError(f"Tool argument has an invalid type: {key}")
        if spec.permission is PermissionTier.EXTERNAL and not external_approval:
            context.record("tool_blocked", {"tool": name, "reason": "approval_required"})
            raise ApprovalRequired("This action requires explicit, action-specific user approval.")
        context.record("tool_started", {"tool": name, "permission": spec.permission.value})
        callback_id = None
        if spec.cancel_handler is not None:
            callback_id = context.add_cancel_callback(spec.cancel_handler)
        try:
            context.raise_if_cancelled()
            result = _bounded_json_value(
                spec.handler(dict(arguments)), max_bytes=spec.max_result_bytes
            )
            context.raise_if_cancelled()
        except Exception as exc:
            context.record("tool_failed", {"tool": name, "error_type": type(exc).__name__})
            raise
        finally:
            context.remove_cancel_callback(callback_id)
        context.record("tool_succeeded", {"tool": name})
        return result


class AgentKernel:
    """Coordinates one bounded task; planning remains an injected component."""

    def __init__(
        self, tools: ToolRegistry | None = None,
        security_center: SecurityCenter | None = None,
    ) -> None:
        if security_center is not None and not isinstance(security_center, SecurityCenter):
            raise TypeError("security_center must be a SecurityCenter")
        self.tools = tools or ToolRegistry()
        self.security_center = security_center

    def run_step(
        self,
        context: TaskContext,
        tool_name: str,
        arguments: Mapping[str, Any],
        *,
        external_approval: bool = False,
    ) -> Any:
        context.raise_if_cancelled()
        if context.status in {TaskStatus.SUCCEEDED, TaskStatus.FAILED, TaskStatus.CANCELLED}:
            raise RuntimeError("Cannot execute a step for a finished task")
        context.status = TaskStatus.RUNNING
        try:
            if self.security_center is not None:
                with self.tools._lock:
                    spec = self.tools._tools.get(tool_name)
                if spec is None:
                    raise PermissionError("Tool is not registered")
                self.security_center.authorize(spec)
                context.record("security_policy_allowed", {
                    "tool": tool_name,
                    "policy_revision": self.security_center.snapshot.revision,
                })
            result = self.tools.invoke(
                tool_name, arguments, context, external_approval=external_approval
            )
        except ApprovalRequired:
            context.status = TaskStatus.WAITING_APPROVAL
            raise
        except SecurityPolicyDenied as exc:
            context.record("security_policy_denied", {
                "tool": tool_name,
                "error_type": type(exc).__name__,
            })
            if context.status is not TaskStatus.CANCELLED:
                context.status = TaskStatus.FAILED
            raise
        except Exception:
            if context.status is not TaskStatus.CANCELLED:
                context.status = TaskStatus.FAILED
            raise
        return result
