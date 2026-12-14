"""Sequential execution bridge for validated ARIA Agent Mode plans.

The caller is responsible for obtaining explicit approvals through a trusted UI.
Never populate approved_external_steps from model output or an untrusted plan.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from aria.agent_approval import AgentApprovalManager
from aria.agent_control import AgentControl, ControlState, ControlOwner
from aria.agent_kernel import AgentKernel, TaskContext, TaskStatus
from aria.agent_planner import TaskPlan, validate_plan
from aria.verification import VerificationError, VerificationRule, verify_result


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

    def __init__(self, kernel: AgentKernel, control: AgentControl | None = None) -> None:
        if not isinstance(kernel, AgentKernel):
            raise TypeError("kernel must be an AgentKernel")
        if control is not None and not isinstance(control, AgentControl):
            raise TypeError("control must be an AgentControl")
        self.kernel = kernel
        self.control = control

    def emergency_stop(self, context: TaskContext) -> None:
        """Latch the emergency stop and signal the active task's cooperative hooks."""
        if self.control is None:
            raise RuntimeError("Emergency stop requires an AgentControl instance")
        if not isinstance(context, TaskContext):
            raise TypeError("context must be a TaskContext")
        self.control.emergency_stop()
        context.cancel()
        context.record("emergency_stop_requested", {
            "control_revision": self.control.snapshot.revision,
        })

    def execute(
        self,
        plan: TaskPlan,
        context: TaskContext,
        *,
        approval_manager: AgentApprovalManager | None = None,
        approval_tokens: Mapping[str, str] | None = None,
        authenticated_user_id: str | None = None,
        verification_rules: Mapping[str, tuple[VerificationRule, ...]] | None = None,
    ) -> PlanExecutionReport:
        ordered_steps = validate_plan(plan)
        tokens = {} if approval_tokens is None else dict(approval_tokens)
        if any(not isinstance(key, str) or not isinstance(value, str) or not value for key, value in tokens.items()):
            raise TypeError("approval_tokens must map step IDs to non-empty tokens")
        known_ids = {step.step_id for step in ordered_steps}
        rules_by_step = {} if verification_rules is None else verification_rules
        if not isinstance(rules_by_step, Mapping):
            raise TypeError("verification_rules must map step IDs to rule tuples")
        if any(not isinstance(key, str) for key in rules_by_step):
            raise TypeError("verification rule keys must be step ID strings")
        if not set(rules_by_step).issubset(known_ids):
            raise ValueError("Verification references a step outside this plan")
        # Preflight all rule sets before any tool can cause side effects.
        for rule_set in rules_by_step.values():
            if not isinstance(rule_set, tuple):
                raise VerificationError("Each step's rules must be a tuple")
            verify_result(None, rule_set)
        if not set(tokens).issubset(known_ids):
            raise ValueError("Approval references a step outside this plan")
        if tokens and (
            not isinstance(approval_manager, AgentApprovalManager)
            or not isinstance(authenticated_user_id, str)
        ):
            raise TypeError("Tokens require an approval manager and authenticated user ID")

        results: list[StepResult] = []
        control_blocked_status: TaskStatus | None = None
        context.record("plan_started", {
            "objective": plan.objective[:256],
            "total_steps": len(ordered_steps),
        })
        for step in ordered_steps:
            if context.status is TaskStatus.CANCELLED:
                break
            if self.control is not None and not self.control.may_start_aria_action():
                snapshot = self.control.snapshot
                if snapshot.state is ControlState.CANCELLED:
                    control_blocked_status = TaskStatus.CANCELLED
                elif snapshot.state is ControlState.EMERGENCY_STOPPED:
                    control_blocked_status = TaskStatus.EMERGENCY_STOPPED
                elif snapshot.state is ControlState.PAUSED:
                    control_blocked_status = TaskStatus.PAUSED
                elif snapshot.owner is ControlOwner.USER:
                    control_blocked_status = TaskStatus.WAITING_USER
                else:
                    control_blocked_status = TaskStatus.PAUSED
                results.append(StepResult(
                    step_id=step.step_id,
                    status="blocked",
                    error_type="AgentControlBlocked",
                ))
                context.record("step_blocked_by_control", {
                    "step_id": step.step_id,
                    "control_owner": snapshot.owner.value,
                    "control_state": snapshot.state.value,
                })
                break
            context.record("step_started", {
                "step_id": step.step_id,
                "tool": step.tool_name,
            })
            try:
                external_approval = False
                token = tokens.get(step.step_id)
                if token is not None:
                    assert approval_manager is not None
                    assert authenticated_user_id is not None
                    approval_manager.consume_approval(
                        token, context, step,
                        authenticated_user_id=authenticated_user_id,
                    )
                    external_approval = True
                result = self.kernel.run_step(
                    context,
                    step.tool_name,
                    step.arguments,
                    external_approval=external_approval,
                )
                step_rules = rules_by_step.get(step.step_id)
                if step_rules is not None:
                    verification = verify_result(result, step_rules)
                    if not verification.passed:
                        error_type = "ResultVerificationFailed"
                        context.record("step_verification_failed", {
                            "step_id": step.step_id,
                            "failed_checks": verification.failed_count,
                            "total_checks": len(verification.checks),
                        })
                        results.append(StepResult(
                            step_id=step.step_id,
                            status="failed",
                            error_type=error_type,
                        ))
                        break
            except Exception as exc:
                error_type = type(exc).__name__
                context.record("step_failed", {
                    "step_id": step.step_id,
                    "tool": step.tool_name,
                    "error_type": error_type,
                })
                results.append(StepResult(
                    step_id=step.step_id,
                    status="failed",
                    error_type=error_type,
                ))
                break
            context.record("step_succeeded", {
                "step_id": step.step_id,
                "tool": step.tool_name,
            })
            results.append(StepResult(
                step_id=step.step_id,
                status="succeeded",
                result=result,
            ))

        if self.control is not None and self.control.snapshot.state is ControlState.EMERGENCY_STOPPED:
            final_status = TaskStatus.EMERGENCY_STOPPED
        elif context.status is TaskStatus.CANCELLED:
            final_status = TaskStatus.CANCELLED
        elif control_blocked_status is not None:
            final_status = control_blocked_status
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
