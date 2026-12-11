"""JSON-output adapter for connecting an injected model to Agent Mode planning.

The model transport is deliberately injected by trusted application code.
This module performs no network access, reads no credentials, and never
executes model output. All returned JSON is parsed by the strict plan parser.
"""
from __future__ import annotations

from typing import Callable

from aria.agent_plan_json import PlanJSONError, plan_from_json
from aria.agent_planner import TaskPlan
from aria.agent_planner_interface import PlannerRequest, PlannerProviderError


JSONCompletion = Callable[[PlannerRequest], str | bytes]


class JSONPlannerProvider:
    """Adapt a trusted JSON-completion callable to the PlannerProvider contract."""

    def __init__(self, complete_json: JSONCompletion) -> None:
        if not callable(complete_json):
            raise TypeError("complete_json must be callable")
        self._complete_json = complete_json

    def create_plan(self, request: PlannerRequest) -> TaskPlan:
        if not isinstance(request, PlannerRequest):
            raise TypeError("request must be a PlannerRequest")
        try:
            response = self._complete_json(request)
            return plan_from_json(response, max_steps=request.max_steps)
        except PlanJSONError as exc:
            raise PlannerProviderError("Model returned invalid plan JSON") from exc
        except PlannerProviderError:
            raise
        except Exception as exc:
            # Do not leak provider errors, response fragments, or credentials.
            raise PlannerProviderError("JSON completion provider failed") from exc
