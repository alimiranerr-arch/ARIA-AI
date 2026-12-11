import json

import pytest

from aria.agent_plan_json_provider import JSONPlannerProvider
from aria.agent_planner import TaskPlan
from aria.agent_planner_interface import (
    PlannerProviderError, PlannerRequest, request_plan,
)


def response():
    return json.dumps({
        "objective": "Find and summarize sources",
        "steps": [{
            "step_id": "find",
            "objective": "Find sources",
            "tool_name": "search",
            "arguments": {"query": "ARIA"},
            "success_criteria": ["Sources are returned"],
        }],
    })


def test_json_provider_adapts_completion_to_existing_planner_contract():
    seen = []
    provider = JSONPlannerProvider(lambda request: seen.append(request) or response())
    result = request_plan(provider, "Research ARIA", ("search",))
    assert isinstance(result, TaskPlan)
    assert seen[0].goal == "Research ARIA"
    assert seen[0].available_tools == ("search",)


def test_json_provider_enforces_request_step_limit():
    payload = json.loads(response())
    payload["steps"].append({
        "step_id": "second", "objective": "Second", "tool_name": "search",
        "success_criteria": ["Done"],
    })
    provider = JSONPlannerProvider(lambda request: json.dumps(payload))
    with pytest.raises(PlannerProviderError, match="invalid plan JSON"):
        request_plan(provider, "Research", ("search",), max_steps=1)


def test_json_provider_hides_transport_exception_details():
    def broken(_):
        raise RuntimeError("secret token must not leak")

    provider = JSONPlannerProvider(broken)
    with pytest.raises(PlannerProviderError, match="provider failed") as error:
        request_plan(provider, "Research", ("search",))
    assert "secret token" not in str(error.value)


def test_json_provider_rejects_unregistered_tools():
    payload = json.loads(response())
    payload["steps"][0]["tool_name"] = "shell"
    provider = JSONPlannerProvider(lambda _: json.dumps(payload))
    with pytest.raises(PlannerProviderError, match="allowlist"):
        request_plan(provider, "Research", ("search",))
