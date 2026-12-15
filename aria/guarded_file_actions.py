"""Bridge approved file changes to the trusted Agent Action Journal.

No filesystem adapter is included. The caller must inject a trusted adapter
that applies the exact approved mapping and returns tested compensation
callbacks. Untrusted/model-generated callbacks are never accepted by design.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from aria.agent_action_journal import ActionJournal, Reversibility
from aria.file_change_guard import FileChangeGuard


def apply_approved_file_change(
    guard: FileChangeGuard,
    journal: ActionJournal,
    transaction_id: str,
    payload_digest: str,
    *,
    task_id: str,
    description: str,
    trusted_apply: Callable[
        [dict[str, str]], tuple[Callable[[], None], Callable[[], None]]
    ],
) -> dict[str, Any]:
    """Consume approval, invoke a trusted adapter, and journal its undo/redo.

    This function is an integration boundary, not a filesystem implementation.
    The adapter must return only after it has observed a successful mutation.
    """
    if not isinstance(guard, FileChangeGuard):
        raise TypeError("guard must be a FileChangeGuard")
    if not isinstance(journal, ActionJournal):
        raise TypeError("journal must be an ActionJournal")
    if not isinstance(task_id, str) or not task_id.strip():
        raise ValueError("task_id must be non-empty")
    if not isinstance(description, str) or not description.strip() or len(description) > 512:
        raise ValueError("description must be non-empty and at most 512 characters")
    if not callable(trusted_apply):
        raise TypeError("trusted_apply must be a trusted callable")

    approved_changes = guard.consume_approval(transaction_id, payload_digest)
    try:
        callbacks = trusted_apply(dict(approved_changes))
        if (
            not isinstance(callbacks, tuple)
            or len(callbacks) != 2
            or not callable(callbacks[0])
            or not callable(callbacks[1])
        ):
            raise TypeError("trusted adapter must return callable undo and redo callbacks")
    except Exception:
        guard.record_adapter_result(transaction_id, success=False)
        raise

    try:
        guard.record_adapter_result(
            transaction_id, success=True, observed_digest=payload_digest
        )
        action_id = journal.record_success(
            task_id,
            description,
            Reversibility.REVERSIBLE,
            undo=callbacks[0],
            redo=callbacks[1],
        )
    except Exception as registration_error:
        # The adapter has already changed state. If journaling fails, compensate
        # immediately so the caller is not left with an untracked mutation.
        try:
            callbacks[0]()
        except Exception as rollback_error:
            try:
                if guard.status(transaction_id) == "applied":
                    guard.record_compensation(transaction_id, success=False)
            finally:
                raise RuntimeError(
                    "Action registration failed and adapter rollback also failed"
                ) from rollback_error
        else:
            if guard.status(transaction_id) == "applied":
                guard.record_compensation(transaction_id, success=True)
        raise registration_error
    return {
        "status": "applied",
        "transaction_id": transaction_id,
        "action_id": action_id,
        "changed_files": sorted(approved_changes),
        "undo_available": True,
        "redo_available": False,
    }
