import pytest

from aria.agent_action_journal import (
    ActionJournal,
    ActionState,
    RedoUnavailable,
    Reversibility,
    UndoUnavailable,
)


def test_reversible_action_can_be_undone_and_redone():
    state = {"value": "after"}
    journal = ActionJournal()
    action_id = journal.record_success(
        "task-1", "Rename draft", Reversibility.REVERSIBLE,
        undo=lambda: state.update(value="before"),
        redo=lambda: state.update(value="after"),
    )

    assert journal.undo(task_id="task-1") == action_id
    assert state["value"] == "before"
    assert journal.history[0][3] == ActionState.UNDONE.value

    assert journal.redo(task_id="task-1") == action_id
    assert state["value"] == "after"
    assert journal.history[0][3] == ActionState.APPLIED.value


def test_irreversible_latest_action_blocks_undo_of_earlier_action():
    journal = ActionJournal()
    journal.record_success(
        "task-1", "Create local draft", Reversibility.REVERSIBLE,
        undo=lambda: None, redo=lambda: None,
    )
    journal.record_success("task-1", "Send external message", Reversibility.IRREVERSIBLE)

    with pytest.raises(UndoUnavailable, match="latest action"):
        journal.undo(task_id="task-1")


def test_conditional_action_is_not_automatically_undoable():
    journal = ActionJournal()
    journal.record_success("task-1", "Update remote page", Reversibility.CONDITIONAL)
    with pytest.raises(UndoUnavailable):
        journal.undo(task_id="task-1")


def test_failed_compensation_keeps_action_applied():
    journal = ActionJournal()

    def fail():
        raise OSError("resource changed")

    journal.record_success(
        "task-1", "Edit file", Reversibility.REVERSIBLE,
        undo=fail, redo=lambda: None,
    )
    with pytest.raises(OSError):
        journal.undo(task_id="task-1")
    assert journal.history[0][3] == ActionState.APPLIED.value


def test_journal_is_scoped_to_task():
    journal = ActionJournal()
    journal.record_success(
        "task-1", "Task one edit", Reversibility.REVERSIBLE,
        undo=lambda: None, redo=lambda: None,
    )
    with pytest.raises(UndoUnavailable):
        journal.undo(task_id="task-2")


def test_redo_requires_previously_undone_action():
    journal = ActionJournal()
    journal.record_success(
        "task-1", "Edit", Reversibility.REVERSIBLE,
        undo=lambda: None, redo=lambda: None,
    )
    with pytest.raises(RedoUnavailable):
        journal.redo(task_id="task-1")


def test_callbacks_required_only_for_fully_reversible_actions():
    journal = ActionJournal()
    with pytest.raises(ValueError, match="callbacks"):
        journal.record_success("task-1", "Edit", Reversibility.REVERSIBLE)
    with pytest.raises(ValueError, match="only"):
        journal.record_success(
            "task-1", "Irreversible", Reversibility.IRREVERSIBLE,
            undo=lambda: None,
        )


def test_history_is_bounded():
    journal = ActionJournal(max_actions=2)
    for number in range(3):
        journal.record_success(
            "task-1", f"Edit {number}", Reversibility.REVERSIBLE,
            undo=lambda: None, redo=lambda: None,
        )
    assert len(journal.history) == 2


def test_invalid_configuration_and_task_ids_rejected():
    with pytest.raises(ValueError):
        ActionJournal(max_actions=0)
    with pytest.raises(ValueError):
        ActionJournal().record_success("", "Edit", Reversibility.IRREVERSIBLE)



def test_new_successful_action_invalidates_stale_redo_but_keeps_audit_history():
    state = []
    journal = ActionJournal()
    first_id = journal.record_success(
        "task-1", "First change", Reversibility.REVERSIBLE,
        undo=lambda: state.append("undo-first"),
        redo=lambda: state.append("redo-first"),
    )
    journal.undo(task_id="task-1")
    second_id = journal.record_success(
        "task-1", "Different new change", Reversibility.REVERSIBLE,
        undo=lambda: state.append("undo-second"),
        redo=lambda: state.append("redo-second"),
    )

    assert journal.history[0][0] == first_id
    assert journal.history[0][3] == ActionState.REDO_INVALIDATED.value
    assert journal.history[1][0] == second_id
    with pytest.raises(RedoUnavailable):
        journal.redo(task_id="task-1")


def test_redo_replays_multiple_undone_actions_in_original_order():
    state = []
    journal = ActionJournal()
    first_id = journal.record_success(
        "task-1", "First change", Reversibility.REVERSIBLE,
        undo=lambda: state.append("undo-first"),
        redo=lambda: state.append("redo-first"),
    )
    second_id = journal.record_success(
        "task-1", "Second change", Reversibility.REVERSIBLE,
        undo=lambda: state.append("undo-second"),
        redo=lambda: state.append("redo-second"),
    )

    assert journal.undo(task_id="task-1") == second_id
    assert journal.undo(task_id="task-1") == first_id
    assert state == ["undo-second", "undo-first"]

    assert journal.redo(task_id="task-1") == first_id
    assert journal.redo(task_id="task-1") == second_id
    assert state == ["undo-second", "undo-first", "redo-first", "redo-second"]


def test_failed_redo_keeps_action_undone_and_retryable():
    state = {"value": "before"}
    attempts = {"count": 0}
    journal = ActionJournal()

    def redo():
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise OSError("resource unavailable")
        state["value"] = "after"

    journal.record_success(
        "task-1", "Edit value", Reversibility.REVERSIBLE,
        undo=lambda: state.update(value="before"),
        redo=redo,
    )
    journal.undo(task_id="task-1")
    assert state["value"] == "before"

    with pytest.raises(OSError, match="resource unavailable"):
        journal.redo(task_id="task-1")
    assert journal.history[0][3] == ActionState.UNDONE.value
    assert state["value"] == "before"

    journal.redo(task_id="task-1")
    assert journal.history[0][3] == ActionState.APPLIED.value
    assert state["value"] == "after"



def test_failed_undo_keeps_action_applied_and_retryable():
    state = {"value": "after"}
    attempts = {"count": 0}
    journal = ActionJournal()

    def undo():
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise OSError("resource temporarily unavailable")
        state["value"] = "before"

    journal.record_success(
        "task-1", "Edit value", Reversibility.REVERSIBLE,
        undo=undo,
        redo=lambda: state.update(value="after"),
    )

    with pytest.raises(OSError, match="resource temporarily unavailable"):
        journal.undo(task_id="task-1")
    assert journal.history[0][3] == ActionState.APPLIED.value
    assert state["value"] == "after"

    journal.undo(task_id="task-1")
    assert journal.history[0][3] == ActionState.UNDONE.value
    assert state["value"] == "before"



def test_reentrant_undo_is_blocked_without_corrupting_outer_transition():
    journal = ActionJournal()
    nested_errors = []

    def undo():
        try:
            journal.undo(task_id="task-1")
        except RuntimeError as error:
            nested_errors.append(str(error))

    journal.record_success(
        "task-1", "Guard reentrant transition", Reversibility.REVERSIBLE,
        undo=undo,
        redo=lambda: None,
    )

    action_id = journal.undo(task_id="task-1")

    assert action_id == journal.history[0][0]
    assert nested_errors == ["An undo/redo operation is already running"]
    assert journal.history[0][3] == ActionState.UNDONE.value



def test_audit_history_records_successful_and_failed_transitions():
    journal = ActionJournal()
    attempts = {"count": 0}

    def fail_once():
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise OSError("temporary failure")

    action_id = journal.record_success(
        "task-audit", "Audited change", Reversibility.REVERSIBLE,
        undo=fail_once,
        redo=lambda: None,
    )

    with pytest.raises(OSError):
        journal.undo(task_id="task-audit")
    journal.undo(task_id="task-audit")

    events = journal.audit_history
    assert [event.event for event in events] == [
        "recorded", "undo_failed", "undo_succeeded"
    ]
    assert all(event.action_id == action_id for event in events)
    assert [event.sequence for event in events] == [1, 2, 3]
    assert events[1].detail == "OSError"
    assert events[2].state == ActionState.UNDONE.value


def test_audit_history_is_a_read_only_snapshot_and_is_bounded():
    journal = ActionJournal(max_actions=1)
    journal.record_success("task-audit", "First", Reversibility.IRREVERSIBLE)
    snapshot = journal.audit_history
    journal.record_success("task-audit", "Second", Reversibility.IRREVERSIBLE)

    assert len(snapshot) == 1
    assert snapshot[0].event == "recorded"
    assert len(journal.audit_history) == 2
    assert [event.sequence for event in journal.audit_history] == [1, 2]




def test_audit_history_can_be_filtered_by_task_and_action():
    journal = ActionJournal()
    first_id = journal.record_success("task-a", "First", Reversibility.IRREVERSIBLE)
    second_id = journal.record_success("task-b", "Second", Reversibility.IRREVERSIBLE)
    journal.record_success("task-a", "Third", Reversibility.IRREVERSIBLE)

    assert [event.action_id for event in journal.get_audit_history(task_id="task-a")] == [
        first_id, journal.audit_history[2].action_id
    ]
    assert [event.action_id for event in journal.get_audit_history(action_id=second_id)] == [
        second_id
    ]
    assert [event.task_id for event in journal.get_audit_history(
        task_id="task-a", action_id=first_id
    )] == ["task-a"]
    assert journal.get_audit_history(task_id="missing") == ()


def test_audit_history_filter_rejects_empty_identifiers():
    journal = ActionJournal()
    with pytest.raises(ValueError, match="task_id"):
        journal.get_audit_history(task_id="")
    with pytest.raises(ValueError, match="action_id"):
        journal.get_audit_history(action_id="   ")


def test_audit_sequence_remains_monotonic_after_old_events_are_trimmed():
    journal = ActionJournal(max_actions=1)
    for number in range(10):
        journal.record_success(
            "task-audit", f"Action {number}", Reversibility.IRREVERSIBLE
        )

    events = journal.audit_history
    assert len(events) == 8
    assert [event.sequence for event in events] == list(range(3, 11))
