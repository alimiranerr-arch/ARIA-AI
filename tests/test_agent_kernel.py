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

    assert kernel.run_step(TaskContext(), "typed_lookup", {"query": "ARIA", "limit": 3}) == "ARIA"
    with pytest.raises(ValueError, match="undeclared"):
        kernel.run_step(TaskContext(), "typed_lookup", {"query": "ARIA", "shell": True})
    with pytest.raises(ValueError, match="missing required"):
        kernel.run_step(TaskContext(), "typed_lookup", {"limit": 3})
    with pytest.raises(TypeError, match="invalid type"):
        kernel.run_step(TaskContext(), "typed_lookup", {"query": "ARIA", "limit": True})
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



def test_tool_payloads_are_bounded_and_json_only():
    registry = ToolRegistry()
    called = []
    registry.register(ToolSpec(
        "bounded",
        lambda args: called.append(args) or {"ok": True},
        PermissionTier.READ_ONLY,
        max_argument_bytes=32,
        max_result_bytes=32,
    ))
    kernel = AgentKernel(registry)
    assert kernel.run_step(TaskContext(), "bounded", {"x": "small"}) == {"ok": True}
    with pytest.raises(ValueError, match="byte limit|oversized"):
        kernel.run_step(TaskContext(), "bounded", {"x": "x" * 100})
    with pytest.raises(TypeError, match="JSON-compatible"):
        kernel.run_step(TaskContext(), "bounded", {"x": object()})
    assert len(called) == 1


def test_oversized_tool_result_fails_closed_and_is_not_returned():
    registry = ToolRegistry()
    registry.register(ToolSpec(
        "large_result",
        lambda args: {"text": "x" * 100},
        PermissionTier.READ_ONLY,
        max_result_bytes=32,
    ))
    context = TaskContext()
    with pytest.raises(ValueError, match="byte limit|oversized"):
        AgentKernel(registry).run_step(context, "large_result", {})
    assert context.status is TaskStatus.FAILED
    assert context.events[-1].kind == "tool_failed"


def test_tool_payload_rejects_non_finite_numbers_and_deep_nesting():
    registry = ToolRegistry()
    registry.register(ToolSpec("bounded", lambda args: args, PermissionTier.READ_ONLY))
    kernel = AgentKernel(registry)
    with pytest.raises(ValueError, match="non-finite"):
        kernel.run_step(TaskContext(), "bounded", {"value": float("nan")})
    nested = {"value": {"value": {"value": {"value": {"value": {"value": {"value": {"value": {"value": 1}}}}}}}}}
    with pytest.raises(ValueError, match="nested too deeply"):
        kernel.run_step(TaskContext(), "bounded", nested)


def test_tool_payload_limits_must_be_positive_bounded_integers():
    registry = ToolRegistry()
    with pytest.raises(ValueError, match="max_argument_bytes"):
        registry.register(ToolSpec(
            "bad_limit", lambda args: None, PermissionTier.READ_ONLY,
            max_argument_bytes=0,
        ))
    with pytest.raises(ValueError, match="max_result_bytes"):
        registry.register(ToolSpec(
            "bad_limit", lambda args: None, PermissionTier.READ_ONLY,
            max_result_bytes=True,
        ))



def test_registered_tool_schema_is_immutable_snapshot():
    argument_types = {"query": str}
    registry = ToolRegistry()
    registry.register(ToolSpec(
        "snapshot",
        lambda args: args["query"],
        PermissionTier.READ_ONLY,
        argument_types=argument_types,
        required_arguments=("query",),
    ))
    argument_types["query"] = int
    argument_types["extra"] = bool
    assert AgentKernel(registry).run_step(
        TaskContext(), "snapshot", {"query": "still a string"}
    ) == "still a string"


@pytest.mark.parametrize("name", ["", "Uppercase", "bad name", "bad/name", "x" * 65])
def test_invalid_tool_names_are_rejected(name):
    registry = ToolRegistry()
    with pytest.raises(ValueError, match="Tool name"):
        registry.register(ToolSpec(name, lambda args: None, PermissionTier.READ_ONLY))


def test_invalid_permission_and_description_are_rejected():
    registry = ToolRegistry()
    with pytest.raises(ValueError, match="permission"):
        registry.register(ToolSpec("bad_permission", lambda args: None, "external"))
    with pytest.raises(ValueError, match="description"):
        registry.register(ToolSpec(
            "bad_description", lambda args: None, PermissionTier.READ_ONLY,
            description="x" * 513,
        ))



def test_cancel_signals_active_tool_cancel_handler_and_marks_task_cancelled():
    from threading import Event, Thread

    started = Event()
    release = Event()
    registry = ToolRegistry()

    def handler(args):
        started.set()
        release.wait(timeout=2)
        return "finished"

    def cancel_handler():
        release.set()

    registry.register(ToolSpec(
        "cooperative",
        handler,
        PermissionTier.WORKSPACE,
        cancel_handler=cancel_handler,
    ))
    context = TaskContext()
    errors = []

    def run():
        try:
            AgentKernel(registry).run_step(context, "cooperative", {})
        except Exception as exc:
            errors.append(exc)

    worker = Thread(target=run)
    worker.start()
    assert started.wait(timeout=2)
    context.cancel()
    worker.join(timeout=2)

    assert not worker.is_alive()
    assert context.status is TaskStatus.CANCELLED
    assert errors and isinstance(errors[0], RuntimeError)
    assert any(event.kind == "tool_failed" for event in context.events)
    assert not any(event.kind == "tool_succeeded" for event in context.events)


def test_cancel_callback_failure_does_not_prevent_other_callbacks():
    context = TaskContext()
    called = []
    context.add_cancel_callback(lambda: (_ for _ in ()).throw(RuntimeError("stop failed")))
    context.add_cancel_callback(lambda: called.append("released"))
    context.cancel()
    assert called == ["released"]
    assert any(event.kind == "cancel_callback_failed" for event in context.events)


def test_cancel_callback_registered_after_cancel_runs_immediately():
    context = TaskContext()
    context.cancel()
    called = []
    assert context.add_cancel_callback(lambda: called.append(True)) is None
    assert called == [True]


def test_tool_rejects_non_callable_cancel_handler():
    registry = ToolRegistry()
    with pytest.raises(ValueError, match="cancel_handler"):
        registry.register(ToolSpec(
            "bad_cancel", lambda args: None, PermissionTier.READ_ONLY,
            cancel_handler="stop",
        ))
