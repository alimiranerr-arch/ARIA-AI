import pytest

from aria.agent_kernel import PermissionTier, ToolRegistry, ToolSpec, AgentKernel, TaskContext
from aria.security_center import (
    SecurityCenter, SecurityDecision, SecurityPolicyDenied, ToolSecurityPolicy,
)


def make_tool(name="lookup", permission=PermissionTier.READ_ONLY, called=None):
    return ToolSpec(name, lambda args: (called.append(name) if called is not None else None) or "ok", permission)


def test_security_center_allows_unconfigured_tool_by_default():
    center = SecurityCenter()
    center.authorize(make_tool())
    assert center.snapshot.revision == 0


def test_security_center_denies_explicitly_blocked_tool():
    center = SecurityCenter()
    center.set_policy(ToolSecurityPolicy("lookup", SecurityDecision.DENY, "Blocked by policy"))
    with pytest.raises(SecurityPolicyDenied, match="Blocked by policy"):
        center.authorize(make_tool())


def test_security_center_lockdown_blocks_every_tool():
    center = SecurityCenter(locked_down=True)
    with pytest.raises(SecurityPolicyDenied, match="global lockdown"):
        center.authorize(make_tool())
    center.set_lockdown(False)
    center.authorize(make_tool())


def test_security_center_policy_removal_restores_default_behavior():
    center = SecurityCenter()
    center.set_policy(ToolSecurityPolicy("lookup", SecurityDecision.DENY, "Maintenance"))
    center.remove_policy("lookup")
    center.authorize(make_tool())


def test_security_center_rejects_invalid_policy_data():
    with pytest.raises(TypeError):
        ToolSecurityPolicy("lookup", "deny", "Not typed")
    with pytest.raises(ValueError):
        ToolSecurityPolicy("lookup", SecurityDecision.DENY, "")
    with pytest.raises(TypeError):
        SecurityCenter(locked_down=1)


def test_security_snapshot_is_immutable():
    center = SecurityCenter()
    center.set_policy(ToolSecurityPolicy("lookup", SecurityDecision.DENY, "Blocked"))
    with pytest.raises(TypeError):
        center.snapshot.policies["other"] = ToolSecurityPolicy(
            "other", SecurityDecision.DENY, "Blocked"
        )


def test_security_center_is_enforced_by_agent_kernel():
    called = []
    registry = ToolRegistry()
    registry.register(make_tool(called=called))
    center = SecurityCenter()
    center.set_policy(ToolSecurityPolicy("lookup", SecurityDecision.DENY, "Policy block"))
    kernel = AgentKernel(registry, security_center=center)
    with pytest.raises(SecurityPolicyDenied):
        kernel.run_step(TaskContext(), "lookup", {})
    assert called == []
