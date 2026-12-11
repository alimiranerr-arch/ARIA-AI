from concurrent.futures import ThreadPoolExecutor

from aria.agent_approval_store import InMemoryApprovalStore


def test_issue_prunes_expired_records_before_capacity_check():
    store = InMemoryApprovalStore()
    assert store.issue("old", {"id": 1}, 5.0, now=1.0, max_pending=1)
    assert store.issue("new", {"id": 2}, 10.0, now=5.0, max_pending=1)
    assert store.consume("old") is None
    assert store.consume("new") == ({"id": 2}, 10.0)


def test_consume_is_atomic_and_one_use_across_threads():
    store = InMemoryApprovalStore()
    assert store.issue("single-token", {"action": "publish"}, 100.0, now=1.0, max_pending=5)

    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(lambda _: store.consume("single-token"), range(24)))

    winners = [result for result in results if result is not None]
    assert winners == [({"action": "publish"}, 100.0)]


def test_capacity_is_enforced():
    store = InMemoryApprovalStore()
    assert store.issue("one", {}, 10.0, now=1.0, max_pending=1)
    assert not store.issue("two", {}, 10.0, now=1.0, max_pending=1)
