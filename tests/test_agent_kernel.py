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



def test_declared_tool_arguments_reject_unknown_missing_and_wrong_types():
    registry = ToolRegistry()
    called = []
    registry.register(ToolSpec(
        "typed_lookup",
        lambda args: called.append(args) or args["query"],
        PermissionTier.READ_ONLY,
        argument_types={"query": str, "limit": int},
        required_arguments=("query",),
    ))
    kernel = AgentKernel(registry)
    context = TaskContext()

    assert kernel.run_step(context, "typed_lookup", {"query": "ARIA", "limit": 3}) == "ARIA"
    with pytest.raises(ValueError, match="undeclared"):
        kernel.run_step(context, "typed_lookup", {"query": "ARIA", "shell": True})
    with pytest.raises(ValueError, match="missing required"):
        kernel.run_step(context, "typed_lookup", {"limit": 3})
    with pytest.raises(TypeError, match="invalid type"):
        kernel.run_step(context, "typed_lookup", {"query": "ARIA", "limit": True})
    assert len(called) == 1


def test_invalid_tool_argument_contract_is_rejected_at_registration():
    registry = ToolRegistry()
    with pytest.raises(ValueError, match="required argument"):
        registry.register(ToolSpec(
            "broken",
            lambda args: None,
            PermissionTier.READ_ONLY,
            argument_types={"query": str},
            required_arguments=("missing",),
        ))
