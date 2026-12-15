"""In-memory action journal primitives for guarded Agent Mode undo/redo.

This module does not execute browser or desktop actions. Trusted adapters must
record only observed successful mutations and supply tested compensation callbacks.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from threading import RLock
from typing import Callable
from uuid import uuid4


class Reversibility(str, Enum):
    REVERSIBLE = "reversible"
    CONDITIONAL = "conditional"
    IRREVERSIBLE = "irreversible"


class ActionState(str, Enum):
    APPLIED = "applied"
    UNDONE = "undone"
    REDO_INVALIDATED = "redo_invalidated"


class UndoUnavailable(RuntimeError):
    """The most recent applied action cannot safely be undone."""


class RedoUnavailable(RuntimeError):
    """The most recently undone action cannot safely be redone."""


@dataclass(frozen=True)
class AuditEvent:
    sequence: int
    action_id: str
    task_id: str
    event: str
    state: str
    detail: str | None = None


@dataclass
class ActionRecord:
    action_id: str
    task_id: str
    description: str
    reversibility: Reversibility
    undo: Callable[[], None] | None
    redo: Callable[[], None] | None
    state: ActionState = ActionState.APPLIED


class ActionJournal:
    """Thread-safe, process-local LIFO journal; callbacks are trusted code only."""

    def __init__(self, *, max_actions: int = 500) -> None:
        if type(max_actions) is not int or not 1 <= max_actions <= 10_000:
            raise ValueError("max_actions must be between 1 and 10000")
        self._max_actions = max_actions
        self._records: list[ActionRecord] = []
        self._events: list[AuditEvent] = []
        self._next_event_sequence = 1
        self._lock = RLock()
        self._busy = False

    def record_success(
        self,
        task_id: str,
        description: str,
        reversibility: Reversibility,
        *,
        undo: Callable[[], None] | None = None,
        redo: Callable[[], None] | None = None,
    ) -> str:
        if not isinstance(task_id, str) or not task_id.strip():
            raise ValueError("task_id must be non-empty")
        if not isinstance(description, str) or not description.strip() or len(description) > 512:
            raise ValueError("description must be non-empty and at most 512 characters")
        if not isinstance(reversibility, Reversibility):
            raise TypeError("reversibility must be a Reversibility value")
        if reversibility is Reversibility.REVERSIBLE and (not callable(undo) or not callable(redo)):
            raise ValueError("reversible actions require trusted undo and redo callbacks")
        if reversibility is not Reversibility.REVERSIBLE and (undo is not None or redo is not None):
            raise ValueError("callbacks are accepted only for fully reversible actions")
        with self._lock:
            if self._busy:
                raise RuntimeError("Cannot record an action while undo/redo is running")
            # A new successful action creates a new history branch. Preserve the
            # old entries for audit, but never replay stale undone work over it.
            for previous in self._records:
                if previous.task_id == task_id and previous.state is ActionState.UNDONE:
                    previous.state = ActionState.REDO_INVALIDATED
                    self._append_event(previous, "redo_invalidated")
            record = ActionRecord(
                action_id=str(uuid4()), task_id=task_id, description=description,
                reversibility=reversibility, undo=undo, redo=redo,
            )
            self._records.append(record)
            if len(self._records) > self._max_actions:
                # Drop only the oldest record; callers must not treat this as durable history.
                self._records.pop(0)
            self._append_event(record, "recorded")
            return record.action_id

    def undo(self, *, task_id: str) -> str:
        return self._transition(task_id=task_id, expected=ActionState.APPLIED, target=ActionState.UNDONE)

    def redo(self, *, task_id: str) -> str:
        return self._transition(task_id=task_id, expected=ActionState.UNDONE, target=ActionState.APPLIED)

    def _transition(self, *, task_id: str, expected: ActionState, target: ActionState) -> str:
        if not isinstance(task_id, str) or not task_id.strip():
            raise ValueError("task_id must be non-empty")
        with self._lock:
            if self._busy:
                raise RuntimeError("An undo/redo operation is already running")
            candidates = [item for item in self._records if item.task_id == task_id and item.state is expected]
            if not candidates:
                error = UndoUnavailable if target is ActionState.UNDONE else RedoUnavailable
                raise error("No matching action is available")
            # Undo walks newest-to-oldest; redo must replay oldest-to-newest
            # so dependent changes are restored in their original order.
            record = candidates[-1] if target is ActionState.UNDONE else candidates[0]
            if target is ActionState.UNDONE:
                if record.reversibility is not Reversibility.REVERSIBLE or record.undo is None:
                    raise UndoUnavailable("The latest action is not safely reversible")
                callback = record.undo
            else:
                if record.reversibility is not Reversibility.REVERSIBLE or record.redo is None:
                    raise RedoUnavailable("The latest undone action cannot be safely replayed")
                callback = record.redo
            self._busy = True
            try:
                # Keep the lock while trusted compensation runs to prevent races.
                try:
                    callback()
                except Exception as error:
                    event = "undo_failed" if target is ActionState.UNDONE else "redo_failed"
                    self._append_event(record, event, detail=type(error).__name__)
                    raise
                record.state = target
                event = "undo_succeeded" if target is ActionState.UNDONE else "redo_succeeded"
                self._append_event(record, event)
                return record.action_id
            finally:
                self._busy = False

    def _append_event(
        self, record: ActionRecord, event: str, *, detail: str | None = None
    ) -> None:
        self._events.append(AuditEvent(
            sequence=self._next_event_sequence,
            action_id=record.action_id,
            task_id=record.task_id,
            event=event,
            state=record.state.value,
            detail=detail,
        ))
        self._next_event_sequence += 1
        # Keep audit storage bounded just like action storage. Sequence numbers
        # remain monotonic even after older diagnostic events are discarded.
        limit = self._max_actions * 8
        if len(self._events) > limit:
            self._events.pop(0)

    @property
    def audit_history(self) -> tuple[AuditEvent, ...]:
        """Return a read-only snapshot of recent journal lifecycle events."""
        with self._lock:
            return tuple(self._events)

    def get_audit_history(
        self, *, task_id: str | None = None, action_id: str | None = None
    ) -> tuple[AuditEvent, ...]:
        """Return a read-only audit snapshot, optionally scoped to a task/action."""
        for name, value in (("task_id", task_id), ("action_id", action_id)):
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError(f"{name} must be non-empty when provided")
        with self._lock:
            return tuple(
                event for event in self._events
                if (task_id is None or event.task_id == task_id)
                and (action_id is None or event.action_id == action_id)
            )

    @property
    def history(self) -> tuple[tuple[str, str, str, str], ...]:
        with self._lock:
            return tuple(
                (item.action_id, item.task_id, item.description, item.state.value)
                for item in self._records
            )
