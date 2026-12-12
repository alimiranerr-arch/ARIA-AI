"""Model-independent boundary for natural-language Agent Mode planners.

This module defines an adapter contract only. It does not call an LLM or
pretend that the current experimental ARIA model can produce reliable plans.
Every proposed plan is structurally validated and restricted to tools supplied
by trusted application code.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from aria.agent_plan_json import PlanJSONError
from aria.agent_planner import PlanValidationError, TaskPlan, validate_plan


@dataclass(frozen=True)
class PlannerRequest:
    goal: str
    available_tools: tuple[str, ...]
    constraints: tuple[str, ...] = ()
    max_steps: int = 20
    tool_catalog: tuple[
        tuple[str, str, str, tuple[str, ...], tuple[str, ...]], ...
    ] = ()


class PlannerProvider(Protocol):
    """Adapter implemented by a future model or a deterministic test double."""

    def create_plan(self, request: PlannerRequest) -> TaskPlan:
        """Return a proposed plan; the caller must still validate and review it."""
        ...


class PlannerProviderError(RuntimeError):
    """Raised when a planner provider returns an unusable proposal."""


def request_plan(
    provider: PlannerProvider,
    goal: str,
    available_tools: tuple[str, ...],
    *,
    constraints: tuple[str, ...] = (),
    max_steps: int = 20,
    tool_catalog: tuple[
        tuple[str, str, str, tuple[str, ...], tuple[str, ...]], ...
    ] = (),
) -> TaskPlan:
    """Ask an injected provider for a plan and enforce trusted tool allowlisting."""
    if not isinstance(goal, str) or not goal.strip():
        raise ValueError("goal must be a non-empty string")
    if not isinstance(available_tools, tuple) or not available_tools or any(
        not isinstance(name, str) or not name.strip() for name in available_tools
    ):
        raise ValueError("available_tools must be a non-empty tuple of tool names")
    if len(set(available_tools)) != len(available_tools):
        raise ValueError("available_tools cannot contain duplicates")
    if not isinstance(constraints, tuple) or any(
        not isinstance(item, str) or not item.strip() for item in constraints
    ):
        raise ValueError("constraints must be a tuple of non-empty strings")
    if isinstance(max_steps, bool) or not isinstance(max_steps, int) or max_steps < 1:
        raise ValueError("max_steps must be a positive integer")
    if not callable(getattr(provider, "create_plan", None)):
        raise TypeError("provider must implement create_plan(request)")

    if not isinstance(tool_catalog, tuple):
        raise ValueError("tool_catalog must be a tuple")
    catalog_names = []
    for item in tool_catalog:
        if (
            not isinstance(item, tuple) or len(item) != 5
            or not isinstance(item[0], str)
            or not isinstance(item[1], str)
            or not isinstance(item[2], str)
            or not isinstance(item[3], tuple)
            or not isinstance(item[4], tuple)
            or any(not isinstance(value, str) for value in item[3] + item[4])
            or not set(item[4]).issubset(item[3])
        ):
            raise ValueError("tool_catalog contains an invalid descriptor")
        catalog_names.append(item[0])
    if catalog_names and (
        len(set(catalog_names)) != len(catalog_names)
        or set(catalog_names) != set(available_tools)
    ):
        raise ValueError("tool_catalog must describe exactly the available tools")

    request = PlannerRequest(
        goal=goal.strip(),
        available_tools=available_tools,
        constraints=constraints,
        max_steps=max_steps,
        tool_catalog=tool_catalog,
    )
    try:
        plan = provider.create_plan(request)
        ordered = validate_plan(plan, max_steps=max_steps)
    except PlannerProviderError:
        raise
    except PlanJSONError as exc:
        raise PlannerProviderError("Planner returned invalid plan JSON") from exc
    except PlanValidationError as exc:
        raise PlannerProviderError("Planner returned an invalid task plan") from exc
    except Exception as exc:
        raise PlannerProviderError("Planner provider failed to create a task plan") from exc

    allowed = set(available_tools)
    unknown = sorted({step.tool_name for step in ordered} - allowed)
    if unknown:
        raise PlannerProviderError("Planner proposed a tool outside the trusted allowlist")
    return plan
