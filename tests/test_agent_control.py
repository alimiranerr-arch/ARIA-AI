import pytest

from aria.agent_control import (
    AgentControl,
    ControlOwner,
    ControlState,
    ControlTransitionError,
)


def test_control_handoff_is_two_way():
    control = AgentControl(initial_owner=ControlOwner.USER)
    assert not control.may_start_aria_action()
    control.handoff_to_aria()
    assert control.may_start_aria_action()
    control.handoff_to_user()
    assert not control.may_start_aria_action()


def test_pause_blocks_aria_and_resume_selects_owner():
    control = AgentControl(initial_owner=ControlOwner.ARIA)
    control.pause()
    assert not control.may_start_aria_action()
    control.resume(owner=ControlOwner.ARIA)
    assert control.may_start_aria_action()


def test_paused_task_cannot_handoff_until_resumed():
    control = AgentControl(initial_owner=ControlOwner.ARIA)
    control.pause()
    with pytest.raises(ControlTransitionError, match="paused"):
        control.handoff_to_user()


def test_emergency_stop_latches_and_blocks_actions_and_handoff():
    control = AgentControl(initial_owner=ControlOwner.ARIA)
    control.emergency_stop()
    assert control.snapshot.state is ControlState.EMERGENCY_STOPPED
    assert not control.may_start_aria_action()
    with pytest.raises(ControlTransitionError):
        control.handoff_to_aria()


def test_emergency_reset_returns_to_paused_not_active():
    control = AgentControl(initial_owner=ControlOwner.ARIA)
    control.emergency_stop()
    control.reset_emergency_stop(owner=ControlOwner.USER)
    assert control.snapshot.state is ControlState.PAUSED
    assert control.snapshot.owner is ControlOwner.USER
    assert not control.may_start_aria_action()


def test_cancel_is_terminal_and_idempotent():
    control = AgentControl(initial_owner=ControlOwner.ARIA)
    first = control.cancel()
    second = control.cancel()
    assert first == second
    assert second.state is ControlState.CANCELLED
    assert not control.may_start_aria_action()
    with pytest.raises(ControlTransitionError):
        control.handoff_to_user()


def test_revision_increments_on_state_changes():
    control = AgentControl()
    start = control.snapshot.revision
    control.handoff_to_aria()
    control.pause()
    control.resume(owner=ControlOwner.USER)
    assert control.snapshot.revision == start + 3


def test_invalid_owner_rejected():
    with pytest.raises(TypeError):
        AgentControl(initial_owner="aria")
    with pytest.raises(TypeError):
        AgentControl().resume(owner="user")
