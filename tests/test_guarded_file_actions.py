import pytest

from aria.agent_action_journal import ActionJournal, RedoUnavailable
from aria.file_change_guard import FileChangeGuard
from aria.guarded_file_actions import apply_approved_file_change


def _approved_transaction():
    guard = FileChangeGuard()
    prepared = guard.prepare(
        {"app.py": "value = 1\n"},
        {"app.py": "value = 2\n"},
    )
    guard.approve(prepared["transaction_id"], user_confirmed=True)
    return guard, prepared


def test_approved_change_is_applied_and_registered_for_undo_redo():
    state = {"content": "value = 1\n"}
    guard, prepared = _approved_transaction()
    journal = ActionJournal()

    def adapter(changes):
        old = state["content"]
        new = changes["app.py"]
        state["content"] = new

        def undo():
            state["content"] = old

        def redo():
            state["content"] = new

        return undo, redo

    result = apply_approved_file_change(
        guard, journal, prepared["transaction_id"], prepared["payload_sha256"],
        task_id="task-1", description="Update app.py", trusted_apply=adapter,
    )
    assert result["status"] == "applied"
    assert result["undo_available"] is True
    assert state["content"] == "value = 2\n"
    assert guard.status(prepared["transaction_id"]) == "applied"

    journal.undo(task_id="task-1")
    assert state["content"] == "value = 1\n"
    journal.redo(task_id="task-1")
    assert state["content"] == "value = 2\n"


def test_adapter_failure_is_recorded_and_not_journaled():
    guard, prepared = _approved_transaction()
    journal = ActionJournal()

    def fail(_changes):
        raise OSError("adapter failed")

    with pytest.raises(OSError, match="adapter failed"):
        apply_approved_file_change(
            guard, journal, prepared["transaction_id"], prepared["payload_sha256"],
            task_id="task-1", description="Update app.py", trusted_apply=fail,
        )
    assert guard.status(prepared["transaction_id"]) == "failed"
    assert journal.history == ()


def test_invalid_adapter_callbacks_do_not_create_journal_entry():
    guard, prepared = _approved_transaction()
    journal = ActionJournal()

    with pytest.raises(TypeError, match="undo and redo"):
        apply_approved_file_change(
            guard, journal, prepared["transaction_id"], prepared["payload_sha256"],
            task_id="task-1", description="Update app.py",
            trusted_apply=lambda _changes: (None, None),
        )
    assert guard.status(prepared["transaction_id"]) == "failed"
    assert journal.history == ()


def test_unapproved_or_wrong_payload_never_reaches_adapter():
    guard, prepared = _approved_transaction()
    journal = ActionJournal()
    called = []

    with pytest.raises(PermissionError):
        apply_approved_file_change(
            guard, journal, prepared["transaction_id"], "wrong",
            task_id="task-1", description="Update app.py",
            trusted_apply=lambda changes: called.append(changes),
        )
    assert called == []
    assert journal.history == ()


def test_requires_trusted_adapter_and_valid_metadata():
    guard, prepared = _approved_transaction()
    journal = ActionJournal()
    with pytest.raises(TypeError):
        apply_approved_file_change(
            guard, journal, prepared["transaction_id"], prepared["payload_sha256"],
            task_id="task-1", description="Update app.py", trusted_apply=None,
        )
    with pytest.raises(ValueError):
        apply_approved_file_change(
            guard, journal, prepared["transaction_id"], prepared["payload_sha256"],
            task_id="", description="Update app.py", trusted_apply=lambda _: (lambda: None, lambda: None),
        )


def test_journal_registration_failure_compensates_applied_change(monkeypatch):
    state = {"content": "value = 1\\n"}
    guard, prepared = _approved_transaction()
    journal = ActionJournal()

    def adapter(changes):
        old = state["content"]
        new = changes["app.py"]
        state["content"] = new
        return (
            lambda: state.update(content=old),
            lambda: state.update(content=new),
        )

    def reject_record(*_args, **_kwargs):
        raise RuntimeError("journal unavailable")

    monkeypatch.setattr(journal, "record_success", reject_record)
    with pytest.raises(RuntimeError, match="journal unavailable"):
        apply_approved_file_change(
            guard, journal, prepared["transaction_id"], prepared["payload_sha256"],
            task_id="task-1", description="Update app.py", trusted_apply=adapter,
        )

    assert state["content"] == "value = 1\\n"
    assert guard.status(prepared["transaction_id"]) == "rolled_back"
    assert journal.history == ()


def test_failed_compensation_is_reported_and_audited(monkeypatch):
    guard, prepared = _approved_transaction()
    journal = ActionJournal()

    def adapter(_changes):
        def undo():
            raise OSError("rollback failed")
        return undo, lambda: None

    monkeypatch.setattr(
        journal, "record_success",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("journal unavailable")),
    )
    with pytest.raises(RuntimeError, match="rollback also failed"):
        apply_approved_file_change(
            guard, journal, prepared["transaction_id"], prepared["payload_sha256"],
            task_id="task-1", description="Update app.py", trusted_apply=adapter,
        )
    assert guard.status(prepared["transaction_id"]) == "rollback_failed"
