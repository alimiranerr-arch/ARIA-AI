"""Deterministic task-plan validation for ARIA Agent Mode.

This module validates plans; it does not invent plans from natural language,
execute tools, or grant permissions. A trusted planner may construct TaskPlan
objects, then the kernel must authorize every execution step separately.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any, Mapping


_STEP_ID = re.compile(r"^[a-zA-Z][a-zA-Z0-9_-]{0,63}$")
_TOOL_NAME = re.compile(r"^[a-zA-Z][a-zA-Z0-9_.-]{0,127}$")
_MAX_STEPS = 100


@dataclass(frozen=True)
class PlanStep:
    step_id: str
    objective: str
    tool_name: str
    arguments: Mapping[str, Any] = field(default_factory=dict)
    depends_on: tuple[str, ...] = ()
    success_criteria: tuple[str, ...] = ()


@dataclass(frozen=True)
class TaskPlan:
    objective: str
    steps: tuple[PlanStep, ...]
    constraints: tuple[str, ...] = ()


class PlanValidationError(ValueError):
    """Raised when a proposed plan is incomplete or unsafe to schedule."""


def validate_plan(plan: TaskPlan, *, max_steps: int = _MAX_STEPS) -> tuple[PlanStep, ...]:
    """Validate a plan and return a stable topological execution order."""
    if not isinstance(plan, TaskPlan):
        raise PlanValidationError("A TaskPlan instance is required")
    if not isinstance(plan.objective, str) or not plan.objective.strip():
        raise PlanValidationError("Plan objective must be non-empty")
    if not isinstance(plan.steps, tuple) or not plan.steps:
        raise PlanValidationError("Plan must contain at least one step")
    if isinstance(max_steps, bool) or not isinstance(max_steps, int) or max_steps < 1:
        raise PlanValidationError("max_steps must be a positive integer")
    if len(plan.steps) > max_steps:
        raise PlanValidationError("Plan exceeds the configured step limit")

    by_id: dict[str, PlanStep] = {}
    for step in plan.steps:
        if not isinstance(step, PlanStep):
            raise PlanValidationError("Every plan entry must be a PlanStep")
        if not isinstance(step.step_id, str) or not _STEP_ID.fullmatch(step.step_id):
            raise PlanValidationError("Each step needs a valid unique step_id")
        if step.step_id in by_id:
            raise PlanValidationError(f"Duplicate step_id: {step.step_id}")
        if not isinstance(step.objective, str) or not step.objective.strip():
            raise PlanValidationError(f"Step {step.step_id} needs an objective")
        if not isinstance(step.tool_name, str) or not _TOOL_NAME.fullmatch(step.tool_name):
            raise PlanValidationError(f"Step {step.step_id} needs a valid tool_name")
        if not isinstance(step.arguments, Mapping):
            raise PlanValidationError(f"Step {step.step_id} arguments must be a mapping")
        if not isinstance(step.depends_on, tuple) or any(
            not isinstance(item, str) or not item for item in step.depends_on
        ):
            raise PlanValidationError(f"Step {step.step_id} dependencies must be a tuple of IDs")
        if len(step.depends_on) != len(set(step.depends_on)):
            raise PlanValidationError(f"Step {step.step_id} has duplicate dependencies")
        if not isinstance(step.success_criteria, tuple) or not step.success_criteria or any(
            not isinstance(item, str) or not item.strip() for item in step.success_criteria
        ):
            raise PlanValidationError(f"Step {step.step_id} needs explicit success criteria")
        by_id[step.step_id] = step

    for step in plan.steps:
        for dependency in step.depends_on:
            if dependency not in by_id:
                raise PlanValidationError(
                    f"Step {step.step_id} depends on unknown step {dependency}"
                )
            if dependency == step.step_id:
                raise PlanValidationError(f"Step {step.step_id} cannot depend on itself")

    # Stable Kahn topological sort: among ready steps, preserve authored order.
    authored_order = {step.step_id: index for index, step in enumerate(plan.steps)}
    remaining = {step.step_id: set(step.depends_on) for step in plan.steps}
    ordered: list[PlanStep] = []
    while remaining:
        ready = sorted(
            (step_id for step_id, deps in remaining.items() if not deps),
            key=authored_order.__getitem__,
        )
        if not ready:
            raise PlanValidationError("Plan dependencies contain a cycle")
        for step_id in ready:
            ordered.append(by_id[step_id])
            del remaining[step_id]
        completed = set(ready)
        for dependencies in remaining.values():
            dependencies.difference_update(completed)

    return tuple(ordered)
