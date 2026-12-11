from concurrent.futures import ThreadPoolExecutor
import sqlite3

from aria.agent_approval_store import (
    ApprovalRecord,
    InMemoryApprovalStore,
    SQLiteApprovalStore,
)


def record(action="publish"):
    return ApprovalRecord(
        task_id="task-1",
        step_id="step-1",
        tool_name="social.publish",
        arguments_digest="a" * 64,
        authenticated_user_id="user-1",
    )


def test_issue_prunes_expired_records_before_capacity_check():
    store = InMemoryApprovalStore()
    assert store.issue("old", record(), 5.0, now=1.0, max_pending=1)
    assert store.issue("new", record(), 10.0, now=5.0, max_pending=1)
    assert store.consume("old") is None
    assert store.consume("new") == (record(), 10.0)


def test_consume_is_atomic_and_one_use_across_threads():
    store = InMemoryApprovalStore()
    assert store.issue("single-token", record(), 100.0, now=1.0, max_pending=5)

    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(lambda _: store.consume("single-token"), range(24)))

    winners = [result for result in results if result is not None]
    assert winners == [(record(), 100.0)]


def test_capacity_is_enforced():
    store = InMemoryApprovalStore()
    assert store.issue("one", record(), 10.0, now=1.0, max_pending=1)
    assert not store.issue("two", record(), 10.0, now=1.0, max_pending=1)


def test_sqlite_store_survives_reopening_and_never_persists_raw_token(tmp_path):
    database = tmp_path / "approvals.sqlite3"
    token = "opaque-secret-token"
    first = SQLiteApprovalStore(database)
    assert first.issue(token, record(), 500.0, now=100.0, max_pending=10)

    reopened = SQLiteApprovalStore(database)
    assert reopened.consume(token) == (record(), 500.0)
    assert reopened.consume(token) is None
    assert token.encode() not in database.read_bytes()


def test_sqlite_store_enforces_capacity_and_prunes_expired_records(tmp_path):
    store = SQLiteApprovalStore(tmp_path / "capacity.sqlite3")
    assert store.issue("old", record(), 5.0, now=1.0, max_pending=1)
    assert store.issue("new", record(), 10.0, now=5.0, max_pending=1)
    assert store.consume("old") is None
    assert store.consume("new") == (record(), 10.0)


def test_sqlite_store_consumption_is_atomic_across_instances_and_threads(tmp_path):
    database = tmp_path / "race.sqlite3"
    assert SQLiteApprovalStore(database).issue(
        "one-winner", record(), 100.0, now=1.0, max_pending=5
    )

    def consume(_):
        return SQLiteApprovalStore(database).consume("one-winner")

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(consume, range(16)))

    assert [result for result in results if result is not None] == [(record(), 100.0)]


def test_sqlite_store_rejects_symlink_database_path(tmp_path):
    target = tmp_path / "target.sqlite3"
    target.touch()
    link = tmp_path / "linked.sqlite3"
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        return
    import pytest
    with pytest.raises(ValueError, match="symlink"):
        SQLiteApprovalStore(link)
