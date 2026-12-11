"""Strict JSON decoding for model-proposed ARIA Agent Mode plans.

Model output is untrusted data. This parser accepts a small documented schema,
rejects duplicate/unknown fields and oversized payloads, and always runs the
existing structural plan validator. It does not execute tools or grant rights.
"""
from __future__ import annotations

import json
from typing import Any

from aria.agent_planner import PlanStep, PlanValidationError, TaskPlan, validate_plan


MAX_PLAN_JSON_BYTES = 65_536
_TOP_LEVEL_FIELDS = {"objective", "steps", "constraints"}
_STEP_FIELDS = {
    "step_id", "objective", "tool_name", "arguments",
    "depends_on", "success_criteria",
}


class PlanJSONError(ValueError):
    """Raised when untrusted JSON cannot be converted into a valid task plan."""


def _object_without_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise PlanJSONError("Plan JSON contains a duplicate object key")
        result[key] = value
    return result


def _reject_constant(_: str) -> None:
    raise PlanJSONError("Plan JSON contains a non-standard numeric constant")


def _string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PlanJSONError(f"{field} must be a non-empty string")
    return value


def _string_tuple(value: Any, field: str, *, required: bool) -> tuple[str, ...]:
    if value is None and not required:
        return ()
    if not isinstance(value, list):
        raise PlanJSONError(f"{field} must be an array of strings")
    result = tuple(_string(item, field) for item in value)
    return result


def plan_from_json(payload: str | bytes, *, max_steps: int = 20) -> TaskPlan:
    """Parse a bounded JSON plan and validate dependencies and step structure."""
    if isinstance(payload, bytes):
        if len(payload) > MAX_PLAN_JSON_BYTES:
            raise PlanJSONError("Plan JSON exceeds the byte limit")
        try:
            text = payload.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise PlanJSONError("Plan JSON must be valid UTF-8") from exc
    elif isinstance(payload, str):
        try:
            size = len(payload.encode("utf-8"))
        except UnicodeEncodeError as exc:
            raise PlanJSONError("Plan JSON contains invalid Unicode") from exc
        if size > MAX_PLAN_JSON_BYTES:
            raise PlanJSONError("Plan JSON exceeds the byte limit")
        text = payload
    else:
        raise TypeError("payload must be UTF-8 text or bytes")

    if isinstance(max_steps, bool) or not isinstance(max_steps, int) or max_steps < 1:
        raise ValueError("max_steps must be a positive integer")

    try:
        data = json.loads(
            text,
            object_pairs_hook=_object_without_duplicate_keys,
            parse_constant=_reject_constant,
        )
    except PlanJSONError:
        raise
    except (json.JSONDecodeError, RecursionError) as exc:
        raise PlanJSONError("Planner returned malformed JSON") from exc

    if not isinstance(data, dict):
        raise PlanJSONError("Plan JSON root must be an object")
    unknown = set(data) - _TOP_LEVEL_FIELDS
    if unknown:
        raise PlanJSONError("Plan JSON contains unsupported top-level fields")
    objective = _string(data.get("objective"), "objective")
    raw_steps = data.get("steps")
    if not isinstance(raw_steps, list) or not raw_steps:
        raise PlanJSONError("steps must be a non-empty array")
    if len(raw_steps) > max_steps:
        raise PlanJSONError("Plan exceeds the configured step limit")
    constraints = _string_tuple(data.get("constraints", []), "constraints", required=True)

    steps: list[PlanStep] = []
    for index, raw in enumerate(raw_steps):
        if not isinstance(raw, dict):
            raise PlanJSONError(f"steps[{index}] must be an object")
        if set(raw) - _STEP_FIELDS:
            raise PlanJSONError(f"steps[{index}] contains unsupported fields")
        arguments = raw.get("arguments", {})
        if not isinstance(arguments, dict):
            raise PlanJSONError(f"steps[{index}].arguments must be an object")
        steps.append(
            PlanStep(
                step_id=_string(raw.get("step_id"), f"steps[{index}].step_id"),
                objective=_string(raw.get("objective"), f"steps[{index}].objective"),
                tool_name=_string(raw.get("tool_name"), f"steps[{index}].tool_name"),
                arguments=arguments,
                depends_on=_string_tuple(
                    raw.get("depends_on", []), f"steps[{index}].depends_on", required=True
                ),
                success_criteria=_string_tuple(
                    raw.get("success_criteria"), f"steps[{index}].success_criteria",
                    required=True,
                ),
            )
        )

    plan = TaskPlan(objective, tuple(steps), constraints)
    try:
        validate_plan(plan, max_steps=max_steps)
    except PlanValidationError as exc:
        raise PlanJSONError("Planner returned a structurally invalid task plan") from exc
    return plan
