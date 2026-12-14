import pytest

from aria.agent_approval import AgentApprovalManager
from aria.agent_control import AgentControl, ControlOwner
from aria.agent_executor import AgentExecutor
from aria.agent_kernel import (
    AgentKernel, ApprovalRequired, PermissionTier, TaskContext, TaskStatus,
    ToolRegistry, ToolSpec,
)
from aria.agent_planner import PlanStep, TaskPlan


def make_step(step_id, tool, dependencies=()):
    return PlanStep(
        step_id=step_id,
        objective=f"Run {step_id}",
        tool_name=tool,
        arguments={"step": step_id},
        depends_on=dependencies,
        success_criteria=("Tool result is returned",),
    )


def test_executor_runs_steps_in_dependency_order():
    seen = []
    registry = ToolRegistry()
    registry.register(ToolSpec("record", lambda args: seen.append(args["step"]) or args["step"], PermissionTier.READ_ONLY))
    plan = TaskPlan("Complete work", (
        make_step("last", "record", ("middle",)),
        make_step("first", "record"),
        make_step("middle", "record", ("first",)),
    ))
    context = TaskContext()
    report = AgentExecutor(AgentKernel(registry)).execute(plan, context)
    assert seen == ["first", "middle", "last"]
    assert report.succeeded
    assert report.status == TaskStatus.SUCCEEDED.value
    assert len(report.steps) == 3
    event_kinds = [event.kind for event in context.events]
    assert event_kinds.count("step_started") == 3
    assert event_kinds.count("step_succeeded") == 3
    assert event_kinds[-1] == "plan_finished"


def test_executor_stops_after_first_failed_step():
    seen = []
    def fail(args):
        seen.append(args["step"])
        raise RuntimeError("failure")
    registry = ToolRegistry()
    registry.register(ToolSpec("run", fail, PermissionTier.READ_ONLY))
    plan = TaskPlan("Stop safely", (
        make_step("one", "run"),
        make_step("two", "run", ("one",)),
    ))
    context = TaskContext()
    report = AgentExecutor(AgentKernel(registry)).execute(plan, context)
    assert seen == ["one"]
    assert report.status == TaskStatus.FAILED.value
    assert len(report.steps) == 1
    assert report.steps[0].error_type == "RuntimeError"
    failed_event = next(event for event in context.events if event.kind == "step_failed")
    assert failed_event.detail == {
        "step_id": "one",
        "tool": "run",
        "error_type": "RuntimeError",
    }


def test_external_step_waits_for_explicit_step_approval():
    registry = ToolRegistry()
    registry.register(ToolSpec("publish", lambda args: "published", PermissionTier.EXTERNAL))
    plan = TaskPlan("Publish", (make_step("publish_step", "publish"),))
    context = TaskContext()
    report = AgentExecutor(AgentKernel(registry)).execute(plan, context)
    assert report.status == TaskStatus.WAITING_APPROVAL.value
    assert report.steps[0].error_type == "ApprovalRequired"


def test_external_step_runs_when_trusted_caller_approves_exact_step():
    registry = ToolRegistry()
    registry.register(ToolSpec("publish", lambda args: "published", PermissionTier.EXTERNAL))
    plan = TaskPlan("Publish", (make_step("publish_step", "publish"),))
    context = TaskContext()
    approvals = AgentApprovalManager()
    token = approvals.issue_approval(
        context, plan.steps[0], authenticated_user_id="user-1"
    )
    report = AgentExecutor(AgentKernel(registry)).execute(
        plan, context, approval_manager=approvals,
        approval_tokens={"publish_step": token},
        authenticated_user_id="user-1",
    )
    assert report.succeeded
    assert report.steps[0].result == "published"


def test_approval_for_unknown_step_is_rejected():
    plan = TaskPlan("Do work", (make_step("one", "lookup"),))
    registry = ToolRegistry()
    registry.register(ToolSpec("lookup", lambda args: "ok", PermissionTier.READ_ONLY))
    with pytest.raises(ValueError, match="outside this plan"):
        AgentExecutor(AgentKernel(registry)).execute(
            plan, TaskContext(), approval_tokens={"other": "fake"},
            approval_manager=AgentApprovalManager(), authenticated_user_id="user-1",
        )


def test_cancelled_context_does_not_execute_tools():
    seen = []
    registry = ToolRegistry()
    registry.register(ToolSpec("run", lambda args: seen.append(True), PermissionTier.READ_ONLY))
    context = TaskContext()
    context.cancel()
    report = AgentExecutor(AgentKernel(registry)).execute(
        TaskPlan("Cancelled", (make_step("one", "run"),)), context
    )
    assert seen == []
    assert report.status == TaskStatus.CANCELLED.value



def test_executor_rejects_approval_for_modified_action_payload():
    registry = ToolRegistry()
    registry.register(ToolSpec("publish", lambda args: "published", PermissionTier.EXTERNAL))
    original = make_step("publish_step", "publish")
    modified = PlanStep(
        step_id="publish_step", objective="Publish", tool_name="publish",
        arguments={"step": "changed"},
        success_criteria=("The publisher confirms completion",),
    )
    context = TaskContext()
    approvals = AgentApprovalManager()
    token = approvals.issue_approval(context, original, authenticated_user_id="user-1")
    plan = TaskPlan("Publish", (modified,))
    report = AgentExecutor(AgentKernel(registry)).execute(
        plan, context, approval_manager=approvals,
        approval_tokens={"publish_step": token},
        authenticated_user_id="user-1",
    )
    assert report.status == TaskStatus.FAILED.value
    assert report.steps[0].error_type == "PermissionError"



def test_control_owner_user_blocks_next_step_before_tool_invocation():
    seen = []
    registry = ToolRegistry()
    registry.register(ToolSpec("run", lambda args: seen.append(args["step"]), PermissionTier.READ_ONLY))
    control = AgentControl(initial_owner=ControlOwner.USER)
    plan = TaskPlan("Wait for user", (make_step("one", "run"),))
    context = TaskContext()
    report = AgentExecutor(AgentKernel(registry), control=control).execute(plan, context)
    assert seen == []
    assert report.status == TaskStatus.WAITING_USER.value
    assert report.steps[0].status == "blocked"
    assert context.status is TaskStatus.WAITING_USER


def test_paused_control_blocks_step_and_preserves_paused_status():
    seen = []
    registry = ToolRegistry()
    registry.register(ToolSpec("run", lambda args: seen.append(True), PermissionTier.READ_ONLY))
    control = AgentControl(initial_owner=ControlOwner.ARIA)
    control.pause()
    report = AgentExecutor(AgentKernel(registry), control=control).execute(
        TaskPlan("Paused", (make_step("one", "run"),)), TaskContext()
    )
    assert seen == []
    assert report.status == TaskStatus.PAUSED.value


def test_emergency_stop_blocks_step_and_reports_latched_status():
    seen = []
    registry = ToolRegistry()
    registry.register(ToolSpec("run", lambda args: seen.append(True), PermissionTier.READ_ONLY))
    control = AgentControl(initial_owner=ControlOwner.ARIA)
    control.emergency_stop()
    report = AgentExecutor(AgentKernel(registry), control=control).execute(
        TaskPlan("Emergency stop", (make_step("one", "run"),)), TaskContext()
    )
    assert seen == []
    assert report.status == TaskStatus.EMERGENCY_STOPPED.value


def test_control_handoff_to_aria_allows_execution():
    seen = []
    registry = ToolRegistry()
    registry.register(ToolSpec("run", lambda args: seen.append(args["step"]) or "ok", PermissionTier.READ_ONLY))
    control = AgentControl(initial_owner=ControlOwner.USER)
    control.handoff_to_aria()
    report = AgentExecutor(AgentKernel(registry), control=control).execute(
        TaskPlan("Resume", (make_step("one", "run"),)), TaskContext()
    )
    assert seen == ["one"]
    assert report.succeeded



def test_emergency_stop_signals_active_tool_cancel_handler():
    from threading import Event, Thread

    started = Event()
    stopped = Event()
    finished = Event()
    registry = ToolRegistry()

    def handler(args):
        started.set()
        finished.wait(timeout=2)
        return "finished"

    registry.register(ToolSpec(
        "wait", handler, PermissionTier.READ_ONLY,
        cancel_handler=lambda: (stopped.set(), finished.set()),
    ))
    control = AgentControl(initial_owner=ControlOwner.ARIA)
    executor = AgentExecutor(AgentKernel(registry), control=control)
    context = TaskContext()
    plan = TaskPlan("Stop active tool", (make_step("one", "wait"),))
    reports = []
    worker = Thread(target=lambda: reports.append(executor.execute(plan, context)))
    worker.start()

    assert started.wait(timeout=1)
    executor.emergency_stop(context)
    worker.join(timeout=2)

    assert not worker.is_alive()
    assert stopped.is_set()
    assert reports[0].status == TaskStatus.EMERGENCY_STOPPED.value
    assert context.status is TaskStatus.EMERGENCY_STOPPED


def test_emergency_stop_requires_configured_control():
    executor = AgentExecutor(AgentKernel(ToolRegistry()))
    with pytest.raises(RuntimeError, match="requires"):
        executor.emergency_stop(TaskContext())



def test_executor_requires_result_verification_when_rules_are_configured():
    from aria.verification import VerificationOperator, VerificationRule

    registry = ToolRegistry()
    registry.register(ToolSpec(
        "lookup", lambda args: {"record": {"status": "ready"}},
        PermissionTier.READ_ONLY,
    ))
    rules = (
        VerificationRule(
            "status-ready", ("record", "status"),
            VerificationOperator.EQUALS, "ready",
        ),
    )
    report = AgentExecutor(AgentKernel(registry)).execute(
        TaskPlan("Verify result", (make_step("lookup_step", "lookup"),)),
        TaskContext(),
        verification_rules={"lookup_step": rules},
    )
    assert report.succeeded
    assert report.steps[0].result == {"record": {"status": "ready"}}


def test_failed_result_verification_stops_dependent_steps_and_hides_result():
    from aria.verification import VerificationOperator, VerificationRule

    seen = []
    registry = ToolRegistry()
    registry.register(ToolSpec(
        "lookup", lambda args: seen.append("lookup") or {"status": "pending", "secret": "private"},
        PermissionTier.READ_ONLY,
    ))
    registry.register(ToolSpec(
        "publish", lambda args: seen.append("publish") or "published",
        PermissionTier.READ_ONLY,
    ))
    plan = TaskPlan("Do not continue on unverified result", (
        make_step("lookup_step", "lookup"),
        make_step("publish_step", "publish", ("lookup_step",)),
    ))
    context = TaskContext()
    rules = (
        VerificationRule(
            "must-be-ready", ("status",),
            VerificationOperator.EQUALS, "ready",
        ),
    )
    report = AgentExecutor(AgentKernel(registry)).execute(
        plan, context, verification_rules={"lookup_step": rules},
    )
    assert seen == ["lookup"]
    assert report.status == TaskStatus.FAILED.value
    assert len(report.steps) == 1
    assert report.steps[0].error_type == "ResultVerificationFailed"
    assert report.steps[0].result is None
    event = next(event for event in context.events if event.kind == "step_verification_failed")
    assert event.detail == {
        "step_id": "lookup_step",
        "failed_checks": 1,
        "total_checks": 1,
    }
    assert "private" not in repr(event.detail)


def test_invalid_later_verification_rules_are_rejected_before_any_tool_runs():
    from aria.verification import VerificationError, VerificationOperator, VerificationRule

    seen = []
    registry = ToolRegistry()
    registry.register(ToolSpec("run", lambda args: seen.append(args["step"]), PermissionTier.READ_ONLY))
    plan = TaskPlan("Preflight rules", (
        make_step("one", "run"),
        make_step("two", "run", ("one",)),
    ))
    invalid_rules = (
        VerificationRule("bad", ("value",), "equals", 1),
    )
    with pytest.raises(VerificationError):
        AgentExecutor(AgentKernel(registry)).execute(
            plan, TaskContext(),
            verification_rules={
                "two": invalid_rules,
            },
        )
    assert seen == []


def test_verification_rules_cannot_reference_unknown_plan_steps():
    from aria.verification import VerificationOperator, VerificationRule

    registry = ToolRegistry()
    registry.register(ToolSpec("run", lambda args: "ok", PermissionTier.READ_ONLY))
    rules = (
        VerificationRule("exists", (), VerificationOperator.EXISTS),
    )
    with pytest.raises(ValueError, match="outside this plan"):
        AgentExecutor(AgentKernel(registry)).execute(
            TaskPlan("Known step", (make_step("one", "run"),)),
            TaskContext(),
            verification_rules={"unknown": rules},
        )
