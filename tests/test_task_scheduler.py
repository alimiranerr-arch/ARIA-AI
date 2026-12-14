import time

import pytest

from aria.resource_manager import ResourceLimitReached, ResourceManager
from aria.task_scheduler import ScheduledTaskStatus, TaskScheduler


def test_resource_manager_enforces_capacity_and_idempotent_release():
    manager = ResourceManager(max_active=1)
    lease = manager.acquire()
    assert manager.snapshot.active == 1
    with pytest.raises(ResourceLimitReached):
        manager.acquire()
    assert lease.release() is True
    assert lease.release() is False
    assert manager.snapshot.available == 1


def test_resource_lease_context_releases_after_exception():
    manager = ResourceManager(max_active=1)
    with pytest.raises(ValueError):
        with manager.acquire():
            raise ValueError("test")
    assert manager.snapshot.active == 0


def test_scheduler_orders_by_priority_then_fifo():
    scheduler = TaskScheduler(max_queued=3)
    seen = []
    scheduler.submit(lambda: seen.append("low"), priority=-1)
    scheduler.submit(lambda: seen.append("first-high"), priority=5)
    scheduler.submit(lambda: seen.append("second-high"), priority=5)
    scheduler.run_next()
    scheduler.run_next()
    scheduler.run_next()
    assert seen == ["first-high", "second-high", "low"]


def test_scheduler_rejects_queue_overflow_and_invalid_inputs():
    scheduler = TaskScheduler(max_queued=1)
    scheduler.submit(lambda: None)
    with pytest.raises(OverflowError):
        scheduler.submit(lambda: None)
    with pytest.raises(ValueError):
        scheduler.submit(lambda: None, priority=True)
    with pytest.raises(ValueError):
        scheduler.submit(lambda: None, timeout_seconds=0)


def test_cancelled_queued_task_never_runs():
    scheduler = TaskScheduler()
    called = []
    task_id = scheduler.submit(lambda: called.append(True))
    assert scheduler.cancel(task_id)
    assert scheduler.run_next() is None
    assert called == []
    assert scheduler.snapshot.completed[-1].status is ScheduledTaskStatus.CANCELLED


def test_expired_task_is_not_dispatched():
    scheduler = TaskScheduler()
    called = []
    task_id = scheduler.submit(lambda: called.append(True), timeout_seconds=0.001)
    time.sleep(0.01)
    result = scheduler.run_next()
    assert result.task_id == task_id
    assert result.status is ScheduledTaskStatus.EXPIRED
    assert called == []


def test_scheduler_captures_failure_without_leaking_exception_message():
    scheduler = TaskScheduler()
    task_id = scheduler.submit(lambda: (_ for _ in ()).throw(RuntimeError("private detail")))
    result = scheduler.run_next()
    assert result.task_id == task_id
    assert result.status is ScheduledTaskStatus.FAILED
    assert result.error_type == "RuntimeError"
    assert result.result is None


def test_scheduler_releases_capacity_after_callback_failure():
    resources = ResourceManager(max_active=1)
    scheduler = TaskScheduler(resources)
    scheduler.submit(lambda: 1 / 0)
    scheduler.run_next()
    assert resources.snapshot.active == 0
    scheduler.submit(lambda: "available")
    assert scheduler.run_next().result == "available"
