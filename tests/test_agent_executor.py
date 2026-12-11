import pytest

from aria.agent_approval import AgentApprovalManager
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
    report = AgentExecutor(AgentKernel(registry)).execute(plan, TaskContext())
    assert seen == ["one"]
    assert report.status == TaskStatus.FAILED.value
    assert len(report.steps) == 1
    assert report.steps[0].error_type == "RuntimeError"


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
