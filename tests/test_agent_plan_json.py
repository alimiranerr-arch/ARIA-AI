import json

import pytest

from aria.agent_plan_json import MAX_PLAN_JSON_BYTES, PlanJSONError, plan_from_json
from aria.agent_planner import PlanStep, TaskPlan


def valid_payload():
    return {
        "objective": "Research ARIA",
        "constraints": ["Use registered tools only"],
        "steps": [
            {
                "step_id": "search",
                "objective": "Find sources",
                "tool_name": "web.search",
                "arguments": {"query": "ARIA agent architecture"},
                "depends_on": [],
                "success_criteria": ["At least one source is returned"],
            },
            {
                "step_id": "summarize",
                "objective": "Summarize sources",
                "tool_name": "text.summarize",
                "arguments": {"style": "brief"},
                "depends_on": ["search"],
                "success_criteria": ["Summary cites its sources"],
            },
        ],
    }


def test_valid_json_becomes_task_plan_and_preserves_fields():
    plan = plan_from_json(json.dumps(valid_payload()))
    assert isinstance(plan, TaskPlan)
    assert plan.objective == "Research ARIA"
    assert plan.constraints == ("Use registered tools only",)
    assert plan.steps[1].depends_on == ("search",)
    assert plan.steps[0].arguments == {"query": "ARIA agent architecture"}


def test_bytes_payload_is_supported():
    plan = plan_from_json(json.dumps(valid_payload()).encode("utf-8"))
    assert plan.steps[0].step_id == "search"


@pytest.mark.parametrize("payload", [
    "not json",
    "[]",
    '{"objective":"x","steps":[]}',
    '{"objective":"x","steps":[{"step_id":"a","objective":"a","tool_name":"x","success_criteria":[]}]}',
])
def test_malformed_or_invalid_plans_are_rejected(payload):
    with pytest.raises(PlanJSONError):
        plan_from_json(payload)


def test_duplicate_keys_are_rejected_at_every_object_level():
    payload = '{"objective":"first","objective":"second","steps":[]}'
    with pytest.raises(PlanJSONError, match="duplicate"):
        plan_from_json(payload)


def test_unknown_top_level_or_step_fields_are_rejected():
    top = valid_payload()
    top["execute_shell"] = True
    with pytest.raises(PlanJSONError, match="top-level"):
        plan_from_json(json.dumps(top))

    step = valid_payload()
    step["steps"][0]["shell"] = "unsafe"
    with pytest.raises(PlanJSONError, match="unsupported"):
        plan_from_json(json.dumps(step))


def test_non_standard_numbers_and_invalid_utf8_are_rejected():
    with pytest.raises(PlanJSONError, match="numeric"):
        plan_from_json('{"objective":"x","steps":[],"constraints":[NaN]}')
    with pytest.raises(PlanJSONError, match="UTF-8"):
        plan_from_json(b"\xff")


def test_step_limit_is_enforced_before_validation():
    with pytest.raises(PlanJSONError, match="step limit"):
        plan_from_json(json.dumps(valid_payload()), max_steps=1)


def test_byte_limit_is_enforced():
    with pytest.raises(PlanJSONError, match="byte limit"):
        plan_from_json(" " * (MAX_PLAN_JSON_BYTES + 1))


def test_invalid_dependency_graph_is_rejected():
    payload = valid_payload()
    payload["steps"][0]["depends_on"] = ["missing"]
    with pytest.raises(PlanJSONError, match="structurally invalid"):
        plan_from_json(json.dumps(payload))
