import pytest

from aria.agent_approval import AgentApprovalManager
from aria.agent_kernel import AgentKernel, PermissionTier, TaskContext, ToolRegistry, ToolSpec
from aria.agent_planner import PlanStep, TaskPlan
from aria.agent_planner_interface import PlannerRequest
from aria.agent_runner import AgentRunner


class FixedPlanner:
    def __init__(self, plan):
        self.plan = plan
        self.request = None

    def create_plan(self, request: PlannerRequest):
        self.request = request
        return self.plan


def make_plan(tool_name="lookup"):
    return TaskPlan("Look something up", (
        PlanStep(
            "lookup_step", "Look up the requested item", tool_name,
            arguments={"query": "ARIA"},
            success_criteria=("A lookup result is returned",),
        ),
    ))


def test_runner_connects_trusted_registry_planner_and_executor():
    calls = []
    registry = ToolRegistry()
    registry.register(ToolSpec(
        "lookup", lambda args: calls.append(args["query"]) or {"found": True},
        PermissionTier.READ_ONLY, argument_types={"query": str},
        required_arguments=("query",),
    ))
    planner = FixedPlanner(make_plan())
    context = TaskContext()
    result = AgentRunner(AgentKernel(registry), planner).run(
        "Find ARIA", context, constraints=("Use registered tools only",)
    )
    assert planner.request.available_tools == ("lookup",)
    assert planner.request.goal == "Find ARIA"
    assert calls == ["ARIA"]
    assert result.report.succeeded
    assert result.report.steps[0].result == {"found": True}


def test_runner_rejects_provider_tool_not_in_registry():
    registry = ToolRegistry()
    registry.register(ToolSpec("lookup", lambda args: "ok", PermissionTier.READ_ONLY))
    runner = AgentRunner(AgentKernel(registry), FixedPlanner(make_plan("shell")))
    with pytest.raises(Exception, match="allowlist"):
        runner.run("Try a shell", TaskContext())


def test_runner_does_not_auto_approve_external_actions():
    calls = []
    registry = ToolRegistry()
    registry.register(ToolSpec(
        "publish", lambda args: calls.append("published") or "done",
        PermissionTier.EXTERNAL,
    ))
    plan = TaskPlan("Publish", (
        PlanStep("publish_step", "Publish content", "publish",
                 success_criteria=("The publisher confirms completion",)),
    ))
    report = AgentRunner(AgentKernel(registry), FixedPlanner(plan)).run(
        "Publish this", TaskContext()
    ).report
    assert report.status == "waiting_approval"
    assert calls == []


def test_trusted_exact_step_approval_allows_external_action():
    calls = []
    registry = ToolRegistry()
    registry.register(ToolSpec(
        "publish", lambda args: calls.append("published") or "done",
        PermissionTier.EXTERNAL,
    ))
    plan = TaskPlan("Publish", (
        PlanStep("publish_step", "Publish content", "publish",
                 success_criteria=("The publisher confirms completion",)),
    ))
    context = TaskContext()
    approvals = AgentApprovalManager()
    token = approvals.issue_approval(
        context, plan.steps[0], authenticated_user_id="user-1"
    )
    report = AgentRunner(AgentKernel(registry), FixedPlanner(plan)).run(
        "Publish this", context, approval_manager=approvals,
        approval_tokens={"publish_step": token},
        authenticated_user_id="user-1",
    ).report
    assert report.succeeded
    assert calls == ["published"]


def test_runner_rejects_invalid_context():
    registry = ToolRegistry()
    registry.register(ToolSpec("lookup", lambda args: "ok", PermissionTier.READ_ONLY))
    with pytest.raises(TypeError, match="TaskContext"):
        AgentRunner(AgentKernel(registry), FixedPlanner(make_plan())).run("Find", None)
