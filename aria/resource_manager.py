"""Thread-safe bounded task resource leases for ARIA.

This is an application-level concurrency budget, not OS resource isolation.
"""
from __future__ import annotations

from dataclasses import dataclass
from threading import RLock
from uuid import uuid4


class ResourceLimitReached(RuntimeError):
    pass


@dataclass(frozen=True)
class ResourceSnapshot:
    capacity: int
    active: int
    available: int
    lease_ids: tuple[str, ...]


class ResourceLease:
    def __init__(self, manager: "ResourceManager", lease_id: str) -> None:
        self._manager = manager
        self.lease_id = lease_id
        self._released = False
        self._lock = RLock()

    @property
    def released(self) -> bool:
        with self._lock:
            return self._released

    def release(self) -> bool:
        with self._lock:
            if self._released:
                return False
            self._released = True
        self._manager._release(self.lease_id)
        return True

    def __enter__(self) -> "ResourceLease":
        if self.released:
            raise RuntimeError("Cannot enter a released resource lease")
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.release()


class ResourceManager:
    """Limits concurrent application tasks with explicit, idempotent leases."""

    def __init__(self, max_active: int = 4) -> None:
        if type(max_active) is not int or not 1 <= max_active <= 1024:
            raise ValueError("max_active must be an integer from 1 to 1024")
        self._capacity = max_active
        self._leases: set[str] = set()
        self._lock = RLock()

    @property
    def snapshot(self) -> ResourceSnapshot:
        with self._lock:
            active = len(self._leases)
            return ResourceSnapshot(
                capacity=self._capacity,
                active=active,
                available=self._capacity - active,
                lease_ids=tuple(sorted(self._leases)),
            )

    def acquire(self) -> ResourceLease:
        with self._lock:
            if len(self._leases) >= self._capacity:
                raise ResourceLimitReached("No task capacity is currently available")
            lease_id = str(uuid4())
            self._leases.add(lease_id)
        return ResourceLease(self, lease_id)

    def _release(self, lease_id: str) -> None:
        with self._lock:
            if lease_id not in self._leases:
                raise RuntimeError("Unknown resource lease")
            self._leases.remove(lease_id)
