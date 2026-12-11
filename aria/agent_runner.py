"""High-level Agent Mode bridge from an injected planner to the safe executor.

The planner receives only the registered tool-name allowlist. External approvals
must be supplied separately by trusted application code; they are never inferred
from the goal, provider response, or plan text.
"""
from __future__ import annotations

from dataclasses import dataclass

from aria.agent_executor import AgentExecutor, PlanExecutionReport
from aria.agent_kernel import AgentKernel, TaskContext
from aria.agent_planner import TaskPlan
from aria.agent_planner_interface import PlannerProvider, request_plan


@dataclass(frozen=True)
class AgentRunResult:
    plan: TaskPlan
    report: PlanExecutionReport


class AgentRunner:
    """Connect planner, registry allowlist, and executor without granting rights."""

    def __init__(self, kernel: AgentKernel, planner: PlannerProvider) -> None:
        if not isinstance(kernel, AgentKernel):
            raise TypeError("kernel must be an AgentKernel")
        if not callable(getattr(planner, "create_plan", None)):
            raise TypeError("planner must implement create_plan(request)")
        self.kernel = kernel
        self.planner = planner
        self.executor = AgentExecutor(kernel)

    def run(
        self,
        goal: str,
        context: TaskContext,
        *,
        constraints: tuple[str, ...] = (),
        max_steps: int = 20,
        approved_external_steps: frozenset[str] = frozenset(),
    ) -> AgentRunResult:
        if not isinstance(context, TaskContext):
            raise TypeError("context must be a TaskContext")
        # Tool names come from the trusted registry, never from planner output.
        available_tools = tuple(item[0] for item in self.kernel.tools.describe())
        plan = request_plan(
            self.planner,
            goal,
            available_tools,
            constraints=constraints,
            max_steps=max_steps,
        )
        report = self.executor.execute(
            plan,
            context,
            approved_external_steps=approved_external_steps,
        )
        return AgentRunResult(plan=plan, report=report)
