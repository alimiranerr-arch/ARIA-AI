"""Atomic storage contract for one-use Agent Mode approvals.

A production adapter must make issue() and consume() atomic across all workers.
Expiry values are Unix timestamps so they remain meaningful across restarts.
"""
from __future__ import annotations

from threading import RLock
from typing import Protocol, runtime_checkable


@runtime_checkable
class ApprovalStore(Protocol):
    """Minimal atomic contract; implementations must be server-side only."""

    def issue(
        self,
        token: str,
        approval: object,
        expires_at: float,
        *,
        now: float,
        max_pending: int,
    ) -> bool:
        """Prune expired records and insert iff capacity permits, atomically."""
        ...

    def consume(self, token: str) -> tuple[object, float] | None:
        """Atomically remove and return one record, or return None."""
        ...


class InMemoryApprovalStore:
    """Process-local reference store; not durable or shared across workers."""

    def __init__(self) -> None:
        self._records: dict[str, tuple[object, float]] = {}
        self._lock = RLock()

    def issue(
        self,
        token: str,
        approval: object,
        expires_at: float,
        *,
        now: float,
        max_pending: int,
    ) -> bool:
        with self._lock:
            expired = [
                key for key, (_, deadline) in self._records.items()
                if deadline <= now
            ]
            for key in expired:
                self._records.pop(key, None)
            if token in self._records or len(self._records) >= max_pending:
                return False
            self._records[token] = (approval, expires_at)
            return True

    def consume(self, token: str) -> tuple[object, float] | None:
        with self._lock:
            return self._records.pop(token, None)
