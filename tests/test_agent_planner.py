import pytest

from aria.agent_planner import PlanStep, PlanValidationError, TaskPlan, validate_plan


def step(step_id, depends_on=(), tool="lookup"):
    return PlanStep(
        step_id=step_id,
        objective=f"Do {step_id}",
        tool_name=tool,
        depends_on=depends_on,
        success_criteria=("Expected result is verified",),
    )


def test_plan_is_sorted_by_dependencies_and_stably():
    plan = TaskPlan("Complete research", (
        step("publish", ("summarize",), "draft"),
        step("fetch"),
        step("summarize", ("fetch",)),
    ))
    assert [item.step_id for item in validate_plan(plan)] == [
        "fetch", "summarize", "publish"
    ]


def test_independent_steps_keep_authored_order():
    plan = TaskPlan("Independent work", (step("first"), step("second")))
    assert [item.step_id for item in validate_plan(plan)] == ["first", "second"]


def test_empty_plan_is_rejected():
    with pytest.raises(PlanValidationError, match="at least one"):
        validate_plan(TaskPlan("Do work", ()))


def test_duplicate_ids_are_rejected():
    with pytest.raises(PlanValidationError, match="Duplicate"):
        validate_plan(TaskPlan("Do work", (step("same"), step("same"))))


def test_unknown_dependency_is_rejected():
    with pytest.raises(PlanValidationError, match="unknown step"):
        validate_plan(TaskPlan("Do work", (step("one", ("missing",)),)))


def test_dependency_cycle_is_rejected():
    plan = TaskPlan("Do work", (
        step("one", ("two",)),
        step("two", ("one",)),
    ))
    with pytest.raises(PlanValidationError, match="cycle"):
        validate_plan(plan)


def test_self_dependency_is_rejected():
    with pytest.raises(PlanValidationError, match="itself"):
        validate_plan(TaskPlan("Do work", (step("one", ("one",)),)))


def test_success_criteria_are_required():
    invalid = PlanStep("one", "Do one", "lookup", success_criteria=())
    with pytest.raises(PlanValidationError, match="success criteria"):
        validate_plan(TaskPlan("Do work", (invalid,)))


def test_invalid_tool_name_is_rejected():
    with pytest.raises(PlanValidationError, match="tool_name"):
        validate_plan(TaskPlan("Do work", (step("one", tool="../shell"),)))


def test_step_limit_is_enforced():
    plan = TaskPlan("Do work", (step("one"), step("two")))
    with pytest.raises(PlanValidationError, match="step limit"):
        validate_plan(plan, max_steps=1)


def test_plan_type_is_checked():
    with pytest.raises(PlanValidationError, match="TaskPlan"):
        validate_plan({"objective": "not a plan"})


def test_duplicate_dependencies_are_rejected():
    with pytest.raises(PlanValidationError, match="duplicate dependencies"):
        validate_plan(TaskPlan("Do work", (step("one", ("base", "base")), step("base"))))
