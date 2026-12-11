import pytest

from aria.agent_kernel import (
    AgentKernel, ApprovalRequired, PermissionTier, TaskContext, TaskStatus,
    ToolRegistry, ToolSpec,
)


def test_registered_read_tool_runs_and_records_events():
    registry = ToolRegistry()
    registry.register(ToolSpec("lookup", lambda args: args["value"] + 1, PermissionTier.READ_ONLY))
    context = TaskContext()
    result = AgentKernel(registry).run_step(context, "lookup", {"value": 4})
    assert result == 5
    assert [event.kind for event in context.events][-2:] == ["tool_started", "tool_succeeded"]


def test_unregistered_tool_is_denied():
    with pytest.raises(PermissionError, match="not registered"):
        AgentKernel().run_step(TaskContext(), "shell", {})


def test_external_action_requires_explicit_approval():
    registry = ToolRegistry()
    called = []
    registry.register(ToolSpec("publish", lambda args: called.append(args), PermissionTier.EXTERNAL))
    context = TaskContext()
    with pytest.raises(ApprovalRequired):
        AgentKernel(registry).run_step(context, "publish", {"text": "hello"})
    assert called == []
    assert context.status is TaskStatus.WAITING_APPROVAL


def test_external_action_runs_only_after_approval_flag():
    registry = ToolRegistry()
    registry.register(ToolSpec("publish", lambda args: args["text"], PermissionTier.EXTERNAL))
    assert AgentKernel(registry).run_step(
        TaskContext(), "publish", {"text": "approved"}, external_approval=True
    ) == "approved"


def test_cancelled_task_cannot_run():
    context = TaskContext()
    context.cancel()
    assert context.status is TaskStatus.CANCELLED
    with pytest.raises(RuntimeError, match="cancelled"):
        AgentKernel().run_step(context, "missing", {})


def test_duplicate_tool_names_are_rejected():
    registry = ToolRegistry()
    spec = ToolSpec("same", lambda args: None, PermissionTier.READ_ONLY)
    registry.register(spec)
    with pytest.raises(ValueError, match="already registered"):
        registry.register(spec)


def test_event_log_is_bounded():
    context = TaskContext(max_events=2)
    context.record("one")
    context.record("two")
    assert len(context.events) == 2
    assert context.events[-1].kind == "two"


def test_non_mapping_arguments_are_rejected():
    registry = ToolRegistry()
    registry.register(ToolSpec("lookup", lambda args: None, PermissionTier.READ_ONLY))
    with pytest.raises(TypeError, match="mapping"):
        registry.invoke("lookup", [], TaskContext())
