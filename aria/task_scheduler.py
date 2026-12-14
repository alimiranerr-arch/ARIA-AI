"""Bounded, deterministic priority scheduler for trusted ARIA task callbacks.

Callbacks are trusted application code. Deadlines are checked before dispatch;
running callbacks must cooperate with their own cancellation/time limits.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from threading import RLock
from time import monotonic
from typing import Any, Callable
from uuid import uuid4

from aria.resource_manager import ResourceLimitReached, ResourceManager


class ScheduledTaskStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


@dataclass(frozen=True)
class ScheduledTask:
    task_id: str
    priority: int
    sequence: int
    callback: Callable[[], Any]
    deadline: float | None
    status: ScheduledTaskStatus = ScheduledTaskStatus.QUEUED
    result: Any = None
    error_type: str | None = None


@dataclass(frozen=True)
class SchedulerSnapshot:
    queued: tuple[ScheduledTask, ...]
    active: tuple[ScheduledTask, ...]
    completed: tuple[ScheduledTask, ...]


class TaskScheduler:
    """FIFO within priority; bounded queue and shared active-task budget."""

    def __init__(
        self,
        resources: ResourceManager | None = None,
        *,
        max_queued: int = 128,
    ) -> None:
        if type(max_queued) is not int or not 1 <= max_queued <= 100_000:
            raise ValueError("max_queued must be an integer from 1 to 100000")
        if resources is not None and not isinstance(resources, ResourceManager):
            raise TypeError("resources must be a ResourceManager")
        self.resources = resources or ResourceManager()
        self.max_queued = max_queued
        self._lock = RLock()
        self._sequence = 0
        self._queued: list[ScheduledTask] = []
        self._active: dict[str, ScheduledTask] = {}
        self._completed: list[ScheduledTask] = []

    @property
    def snapshot(self) -> SchedulerSnapshot:
        with self._lock:
            return SchedulerSnapshot(
                queued=tuple(sorted(self._queued, key=lambda t: (-t.priority, t.sequence))),
                active=tuple(self._active.values()),
                completed=tuple(self._completed),
            )

    def submit(
        self,
        callback: Callable[[], Any],
        *,
        priority: int = 0,
        timeout_seconds: float | None = None,
    ) -> str:
        if not callable(callback):
            raise TypeError("callback must be callable trusted application code")
        if type(priority) is not int or not -1000 <= priority <= 1000:
            raise ValueError("priority must be an integer from -1000 to 1000")
        if timeout_seconds is not None and (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or timeout_seconds <= 0
        ):
            raise ValueError("timeout_seconds must be positive")
        with self._lock:
            if len(self._queued) >= self.max_queued:
                raise OverflowError("Task queue is full")
            self._sequence += 1
            task_id = str(uuid4())
            deadline = None if timeout_seconds is None else monotonic() + float(timeout_seconds)
            self._queued.append(ScheduledTask(
                task_id, priority, self._sequence, callback, deadline,
            ))
            return task_id

    def cancel(self, task_id: str) -> bool:
        with self._lock:
            for index, task in enumerate(self._queued):
                if task.task_id == task_id:
                    self._queued.pop(index)
                    self._completed.append(ScheduledTask(
                        task.task_id, task.priority, task.sequence, task.callback,
                        task.deadline, ScheduledTaskStatus.CANCELLED,
                    ))
                    return True
            return False

    def run_next(self) -> ScheduledTask | None:
        """Run one eligible callback in the caller's thread; never force-kill it."""
        with self._lock:
            if not self._queued:
                return None
            try:
                lease = self.resources.acquire()
            except ResourceLimitReached:
                return None
            self._queued.sort(key=lambda task: (-task.priority, task.sequence))
            task = self._queued.pop(0)
            if task.deadline is not None and monotonic() >= task.deadline:
                expired = ScheduledTask(
                    task.task_id, task.priority, task.sequence, task.callback,
                    task.deadline, ScheduledTaskStatus.EXPIRED,
                )
                self._completed.append(expired)
                lease.release()
                return expired
            running = ScheduledTask(
                task.task_id, task.priority, task.sequence, task.callback,
                task.deadline, ScheduledTaskStatus.RUNNING,
            )
            self._active[task.task_id] = running
        try:
            result = task.callback()
            completed = ScheduledTask(
                task.task_id, task.priority, task.sequence, task.callback,
                task.deadline, ScheduledTaskStatus.SUCCEEDED, result=result,
            )
        except Exception as exc:
            completed = ScheduledTask(
                task.task_id, task.priority, task.sequence, task.callback,
                task.deadline, ScheduledTaskStatus.FAILED,
                error_type=type(exc).__name__,
            )
        finally:
            lease.release()
        with self._lock:
            self._active.pop(task.task_id, None)
            self._completed.append(completed)
        return completed
