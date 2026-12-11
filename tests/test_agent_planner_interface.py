import pytest

from aria.agent_planner import PlanStep, TaskPlan
from aria.agent_planner_interface import (
    PlannerProviderError, PlannerRequest, request_plan,
)


class FakePlanner:
    def __init__(self, plan):
        self.plan = plan
        self.request = None

    def create_plan(self, request: PlannerRequest):
        self.request = request
        return self.plan


def valid_plan(tool="search"):
    return TaskPlan("Research a topic", (
        PlanStep(
            "step1",
            "Search for sources",
            tool,
            arguments={"query": "ARIA"},
            success_criteria=("A source list is returned",),
        ),
    ))


def test_provider_receives_goal_constraints_and_trusted_tool_list():
    provider = FakePlanner(valid_plan())
    result = request_plan(
        provider,
        "Research ARIA",
        ("search", "summarize"),
        constraints=("Use approved sources",),
        max_steps=4,
    )
    assert result == provider.plan
    assert provider.request.goal == "Research ARIA"
    assert provider.request.available_tools == ("search", "summarize")
    assert provider.request.constraints == ("Use approved sources",)
    assert provider.request.max_steps == 4


def test_provider_cannot_invent_unregistered_tools():
    provider = FakePlanner(valid_plan("shell"))
    with pytest.raises(PlannerProviderError, match="allowlist"):
        request_plan(provider, "Research ARIA", ("search",))


def test_invalid_plan_is_rejected_before_execution():
    provider = FakePlanner(TaskPlan("Empty", ()))
    with pytest.raises(PlannerProviderError, match="invalid task plan"):
        request_plan(provider, "Research ARIA", ("search",))


def test_provider_failure_is_wrapped_without_leaking_exception_text():
    class BrokenPlanner:
        def create_plan(self, request):
            raise RuntimeError("private provider detail")

    with pytest.raises(PlannerProviderError, match="provider failed") as error:
        request_plan(BrokenPlanner(), "Research ARIA", ("search",))
    assert "private provider detail" not in str(error.value)


@pytest.mark.parametrize("goal", ["", "  ", None])
def test_empty_goal_is_rejected(goal):
    with pytest.raises(ValueError, match="goal"):
        request_plan(FakePlanner(valid_plan()), goal, ("search",))


def test_duplicate_tool_allowlist_is_rejected():
    with pytest.raises(ValueError, match="duplicates"):
        request_plan(FakePlanner(valid_plan()), "Research", ("search", "search"))


def test_step_limit_is_passed_to_plan_validator():
    plan = TaskPlan("Two steps", (
        PlanStep("one", "First", "search", success_criteria=("Done",)),
        PlanStep("two", "Second", "search", success_criteria=("Done",)),
    ))
    with pytest.raises(PlannerProviderError, match="invalid task plan"):
        request_plan(FakePlanner(plan), "Research", ("search",), max_steps=1)
