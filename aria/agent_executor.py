"""Sequential execution bridge for validated ARIA Agent Mode plans.

The caller is responsible for obtaining explicit approvals through a trusted UI.
Never populate approved_external_steps from model output or an untrusted plan.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from aria.agent_kernel import AgentKernel, TaskContext, TaskStatus
from aria.agent_planner import TaskPlan, validate_plan


@dataclass(frozen=True)
class StepResult:
    step_id: str
    status: str
    result: Any = None
    error_type: str | None = None


@dataclass(frozen=True)
class PlanExecutionReport:
    task_id: str
    status: str
    steps: tuple[StepResult, ...]

    @property
    def succeeded(self) -> bool:
        return self.status == TaskStatus.SUCCEEDED.value


class AgentExecutor:
    """Run a validated plan in dependency order, stopping on first failure."""

    def __init__(self, kernel: AgentKernel) -> None:
        if not isinstance(kernel, AgentKernel):
            raise TypeError("kernel must be an AgentKernel")
        self.kernel = kernel

    def execute(
        self,
        plan: TaskPlan,
        context: TaskContext,
        *,
        approved_external_steps: frozenset[str] = frozenset(),
    ) -> PlanExecutionReport:
        ordered_steps = validate_plan(plan)
        if not isinstance(approved_external_steps, frozenset) or any(
            not isinstance(item, str) for item in approved_external_steps
        ):
            raise TypeError("approved_external_steps must be a frozenset of step IDs")
        known_ids = {step.step_id for step in ordered_steps}
        if not approved_external_steps.issubset(known_ids):
            raise ValueError("Approval references a step outside this plan")

        results: list[StepResult] = []
        for step in ordered_steps:
            if context.status is TaskStatus.CANCELLED:
                break
            try:
                result = self.kernel.run_step(
                    context,
                    step.tool_name,
                    step.arguments,
                    external_approval=step.step_id in approved_external_steps,
                )
            except Exception as exc:
                results.append(StepResult(
                    step_id=step.step_id,
                    status="failed",
                    error_type=type(exc).__name__,
                ))
                break
            results.append(StepResult(
                step_id=step.step_id,
                status="succeeded",
                result=result,
            ))

        if context.status is TaskStatus.CANCELLED:
            final_status = TaskStatus.CANCELLED
        elif results and results[-1].status == "failed":
            final_status = TaskStatus.WAITING_APPROVAL if (
                results[-1].error_type == "ApprovalRequired"
            ) else TaskStatus.FAILED
        elif len(results) == len(ordered_steps):
            final_status = TaskStatus.SUCCEEDED
        else:
            final_status = TaskStatus.FAILED

        context.status = final_status
        context.record("plan_finished", {
            "status": final_status.value,
            "completed_steps": sum(item.status == "succeeded" for item in results),
            "total_steps": len(ordered_steps),
        })
        return PlanExecutionReport(
            task_id=context.task_id,
            status=final_status.value,
            steps=tuple(results),
        )
