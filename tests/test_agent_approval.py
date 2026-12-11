import pytest

from aria.agent_approval import AgentApprovalManager
from aria.agent_kernel import TaskContext
from aria.agent_planner import PlanStep


def step(arguments=None):
    return PlanStep(
        step_id="publish",
        objective="Publish a post",
        tool_name="social.publish",
        arguments={} if arguments is None else arguments,
        success_criteria=("The post is confirmed published",),
    )


def test_approval_is_bound_to_task_step_payload_and_user():
    manager = AgentApprovalManager()
    context = TaskContext()
    token = manager.issue_approval(context, step({"text": "hello"}), authenticated_user_id="user-1")
    manager.consume_approval(token, context, step({"text": "hello"}), authenticated_user_id="user-1")


@pytest.mark.parametrize(
    ("other_context", "other_step", "other_user"),
    [
        (True, None, "user-1"),
        (False, {"text": "changed"}, "user-1"),
        (False, None, "user-2"),
    ],
)
def test_mismatched_approval_is_rejected_and_consumed(other_context, other_step, other_user):
    manager = AgentApprovalManager()
    context = TaskContext()
    token = manager.issue_approval(context, step({"text": "hello"}), authenticated_user_id="user-1")
    target_context = TaskContext() if other_context else context
    target_step = step(other_step) if other_step is not None else step({"text": "hello"})
    with pytest.raises(PermissionError, match="does not match"):
        manager.consume_approval(token, target_context, target_step, authenticated_user_id=other_user)
    with pytest.raises(PermissionError, match="fresh"):
        manager.consume_approval(token, context, step({"text": "hello"}), authenticated_user_id="user-1")


def test_approval_expires():
    now = [10.0]
    manager = AgentApprovalManager(approval_ttl_seconds=5, clock=lambda: now[0])
    context = TaskContext()
    token = manager.issue_approval(context, step(), authenticated_user_id="user-1")
    now[0] = 15.0
    with pytest.raises(PermissionError, match="expired"):
        manager.consume_approval(token, context, step(), authenticated_user_id="user-1")


def test_approval_is_one_use():
    manager = AgentApprovalManager()
    context = TaskContext()
    action = step()
    token = manager.issue_approval(context, action, authenticated_user_id="user-1")
    manager.consume_approval(token, context, action, authenticated_user_id="user-1")
    with pytest.raises(PermissionError, match="fresh"):
        manager.consume_approval(token, context, action, authenticated_user_id="user-1")


def test_approval_capacity_is_bounded_and_expired_entries_are_pruned():
    now = [1.0]
    manager = AgentApprovalManager(approval_ttl_seconds=2, max_pending_approvals=1, clock=lambda: now[0])
    context = TaskContext()
    manager.issue_approval(context, step(), authenticated_user_id="user-1")
    with pytest.raises(RuntimeError, match="capacity"):
        manager.issue_approval(context, step(), authenticated_user_id="user-1")
    now[0] = 3.0
    manager.issue_approval(context, step(), authenticated_user_id="user-1")


@pytest.mark.parametrize("user_id", ["", " user ", "x" * 257, None])
def test_invalid_authenticated_user_is_rejected(user_id):
    manager = AgentApprovalManager()
    with pytest.raises(ValueError, match="authenticated user"):
        manager.issue_approval(TaskContext(), step(), authenticated_user_id=user_id)


@pytest.mark.parametrize("ttl", [0, -1, 3601, True])
def test_invalid_ttl_is_rejected(ttl):
    with pytest.raises(ValueError, match="TTL"):
        AgentApprovalManager(approval_ttl_seconds=ttl)


def test_non_json_or_oversized_step_arguments_are_rejected():
    manager = AgentApprovalManager()
    context = TaskContext()
    with pytest.raises(ValueError, match="finite JSON"):
        manager.issue_approval(context, step({"bad": object()}), authenticated_user_id="user-1")
    with pytest.raises(ValueError, match="payload limit"):
        manager.issue_approval(context, step({"text": "x" * 17000}), authenticated_user_id="user-1")
