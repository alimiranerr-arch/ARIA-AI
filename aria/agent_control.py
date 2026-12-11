"""Trusted control-ownership state machine for Agent Mode.

This is an in-process primitive. It is not yet wired to a browser, desktop
adapter, authenticated UI, or production task server.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from threading import RLock


class ControlOwner(str, Enum):
    USER = "user"
    ARIA = "aria"


class ControlState(str, Enum):
    ACTIVE = "active"
    PAUSED = "paused"
    EMERGENCY_STOPPED = "emergency_stopped"
    CANCELLED = "cancelled"


class ControlTransitionError(RuntimeError):
    """Raised when a requested control transition is not permitted."""


@dataclass(frozen=True)
class ControlSnapshot:
    owner: ControlOwner
    state: ControlState
    revision: int


class AgentControl:
    """Serializes trusted user/ARIA handoff and stop transitions."""

    def __init__(self, *, initial_owner: ControlOwner = ControlOwner.USER) -> None:
        if not isinstance(initial_owner, ControlOwner):
            raise TypeError("initial_owner must be a ControlOwner")
        self._owner = initial_owner
        self._state = ControlState.ACTIVE
        self._revision = 0
        self._lock = RLock()

    @property
    def snapshot(self) -> ControlSnapshot:
        with self._lock:
            return ControlSnapshot(self._owner, self._state, self._revision)

    def handoff_to_user(self) -> ControlSnapshot:
        return self._handoff(ControlOwner.USER)

    def handoff_to_aria(self) -> ControlSnapshot:
        return self._handoff(ControlOwner.ARIA)

    def _handoff(self, owner: ControlOwner) -> ControlSnapshot:
        with self._lock:
            self._require_not_terminal()
            if self._state is ControlState.PAUSED:
                raise ControlTransitionError("Cannot hand off while paused")
            self._owner = owner
            self._revision += 1
            return self.snapshot

    def pause(self) -> ControlSnapshot:
        with self._lock:
            self._require_active()
            self._state = ControlState.PAUSED
            self._revision += 1
            return self.snapshot

    def resume(self, *, owner: ControlOwner) -> ControlSnapshot:
        if not isinstance(owner, ControlOwner):
            raise TypeError("owner must be a ControlOwner")
        with self._lock:
            if self._state is not ControlState.PAUSED:
                raise ControlTransitionError("Only a paused task can resume")
            self._owner = owner
            self._state = ControlState.ACTIVE
            self._revision += 1
            return self.snapshot

    def emergency_stop(self) -> ControlSnapshot:
        with self._lock:
            if self._state is ControlState.CANCELLED:
                raise ControlTransitionError("Cancelled task cannot be emergency-stopped")
            if self._state is not ControlState.EMERGENCY_STOPPED:
                self._state = ControlState.EMERGENCY_STOPPED
                self._revision += 1
            return self.snapshot

    def reset_emergency_stop(self, *, owner: ControlOwner) -> ControlSnapshot:
        if not isinstance(owner, ControlOwner):
            raise TypeError("owner must be a ControlOwner")
        with self._lock:
            if self._state is not ControlState.EMERGENCY_STOPPED:
                raise ControlTransitionError("Task is not emergency-stopped")
            self._owner = owner
            self._state = ControlState.PAUSED
            self._revision += 1
            return self.snapshot

    def cancel(self) -> ControlSnapshot:
        with self._lock:
            if self._state is ControlState.CANCELLED:
                return self.snapshot
            self._state = ControlState.CANCELLED
            self._revision += 1
            return self.snapshot

    def may_start_aria_action(self) -> bool:
        with self._lock:
            return self._owner is ControlOwner.ARIA and self._state is ControlState.ACTIVE

    def _require_active(self) -> None:
        if self._state is not ControlState.ACTIVE:
            raise ControlTransitionError("Task is not active")

    def _require_not_terminal(self) -> None:
        if self._state in (ControlState.EMERGENCY_STOPPED, ControlState.CANCELLED):
            raise ControlTransitionError("Task is in a terminal control state")
