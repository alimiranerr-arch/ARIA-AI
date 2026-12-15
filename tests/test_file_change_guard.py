import pytest

from aria.file_change_guard import FileChangeGuard


def test_change_requires_explicit_approval_and_exact_digest():
    guard = FileChangeGuard()
    prepared = guard.prepare({"app.py": "value = 1\n"}, {"app.py": "value = 2\n"})
    transaction_id = prepared["transaction_id"]
    digest = prepared["payload_sha256"]

    assert prepared["preview"]["changed_files"] == ["app.py"]
    assert prepared["files_modified"] is False
    assert guard.status(transaction_id) == "awaiting_approval"

    with pytest.raises(PermissionError):
        guard.consume_approval(transaction_id, digest)
    with pytest.raises(PermissionError):
        guard.approve(transaction_id, user_confirmed=False)

    guard.approve(transaction_id, user_confirmed=True)
    with pytest.raises(PermissionError):
        guard.consume_approval(transaction_id, "wrong-digest")

    changes = guard.consume_approval(transaction_id, digest)
    assert changes == {"app.py": "value = 2\n"}
    assert guard.status(transaction_id) == "consumed"
    with pytest.raises(PermissionError):
        guard.consume_approval(transaction_id, digest)


def test_adapter_result_must_confirm_exact_payload():
    guard = FileChangeGuard()
    prepared = guard.prepare({}, {"new.py": "print('ok')\n"})
    transaction_id = prepared["transaction_id"]
    guard.approve(transaction_id, user_confirmed=True)
    guard.consume_approval(transaction_id, prepared["payload_sha256"])

    with pytest.raises(ValueError, match="digest"):
        guard.record_adapter_result(
            transaction_id, success=True, observed_digest="not-the-approved-digest"
        )
    guard.record_adapter_result(
        transaction_id, success=True, observed_digest=prepared["payload_sha256"]
    )
    assert guard.status(transaction_id) == "applied"
    assert [event["event"] for event in guard.audit_log] == [
        "preview_created", "user_approved", "approval_consumed", "adapter_result"
    ]


def test_failed_adapter_result_is_recorded_without_claiming_success():
    guard = FileChangeGuard()
    prepared = guard.prepare({}, {"new.py": "pass\n"})
    transaction_id = prepared["transaction_id"]
    guard.approve(transaction_id, user_confirmed=True)
    guard.consume_approval(transaction_id, prepared["payload_sha256"])
    guard.record_adapter_result(transaction_id, success=False)
    assert guard.status(transaction_id) == "failed"


@pytest.mark.parametrize("path", [
    "../outside.py", "/root/file.py", "C:\\temp\\file.py",
    "folder/../outside.py", "folder//file.py", "./file.py", "",
])
def test_rejects_unsafe_or_non_relative_paths(path):
    with pytest.raises(ValueError):
        FileChangeGuard().prepare({}, {path: "content"})


def test_rejects_invalid_inputs_and_pending_capacity():
    with pytest.raises(ValueError):
        FileChangeGuard(max_pending=0)
    with pytest.raises(TypeError):
        FileChangeGuard().prepare({}, {"app.py": 123})
    guard = FileChangeGuard(max_pending=1)
    guard.prepare({}, {"one.py": "1"})
    with pytest.raises(RuntimeError, match="capacity"):
        guard.prepare({}, {"two.py": "2"})


def test_audit_log_is_snapshot_not_mutable_internal_state():
    guard = FileChangeGuard()
    guard.prepare({}, {"app.py": "pass"})
    snapshot = guard.audit_log
    snapshot[0]["event"] = "tampered"
    assert guard.audit_log[0]["event"] == "preview_created"
