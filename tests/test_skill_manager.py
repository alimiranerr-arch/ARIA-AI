import pytest

from aria.agent_kernel import PermissionTier
from aria.skill_manager import SkillError, SkillManager, SkillSpec


def make_skill(**overrides):
    values = {
        "name": "code_review",
        "version": "1.0.0",
        "description": "Review source code using read-only tools.",
        "tool_names": ("repo.read", "repo.diff"),
        "required_capabilities": ("repository.read",),
        "permission": PermissionTier.READ_ONLY,
        "enabled_by_default": False,
    }
    values.update(overrides)
    return SkillSpec(**values)


def test_skills_are_disabled_by_default_and_listed_deterministically():
    manager = SkillManager()
    manager.register(make_skill(name="zeta"))
    manager.register(make_skill(name="alpha"))
    snapshots = manager.list_skills()
    assert [item.name for item in snapshots] == ["alpha", "zeta"]
    assert all(not item.enabled for item in snapshots)


def test_skill_must_be_enabled_before_tool_authorization():
    manager = SkillManager()
    manager.register(make_skill())
    with pytest.raises(SkillError, match="disabled"):
        manager.authorize_tool("code_review", "repo.read", granted_capabilities={"repository.read"})


def test_enabled_skill_requires_declared_tool_and_capabilities():
    manager = SkillManager()
    manager.register(make_skill())
    manager.enable("code_review")

    with pytest.raises(SkillError, match="capabilities"):
        manager.authorize_tool("code_review", "repo.read")

    with pytest.raises(SkillError, match="not declared"):
        manager.authorize_tool(
            "code_review", "shell.execute",
            granted_capabilities={"repository.read"},
        )

    result = manager.authorize_tool(
        "code_review", "repo.read",
        granted_capabilities={"repository.read"},
    )
    assert result.enabled is True
    assert result.permission is PermissionTier.READ_ONLY


def test_disabling_skill_immediately_blocks_future_authorization():
    manager = SkillManager()
    manager.register(make_skill())
    manager.enable("code_review")
    manager.disable("code_review")
    with pytest.raises(SkillError, match="disabled"):
        manager.authorize_tool(
            "code_review", "repo.read",
            granted_capabilities={"repository.read"},
        )


def test_unknown_skill_cannot_be_enabled_or_authorized():
    manager = SkillManager()
    with pytest.raises(SkillError, match="not registered"):
        manager.enable("unknown")
    with pytest.raises(SkillError, match="not registered"):
        manager.authorize_tool("unknown", "repo.read")


def test_duplicate_skill_registration_is_rejected():
    manager = SkillManager()
    spec = make_skill()
    manager.register(spec)
    with pytest.raises(SkillError, match="already registered"):
        manager.register(spec)


@pytest.mark.parametrize("version", ["1", "v1.0.0", "1.0", "01.0.0", "1.0.0-beta"])
def test_invalid_semantic_versions_are_rejected(version):
    manager = SkillManager()
    with pytest.raises(SkillError, match="MAJOR.MINOR.PATCH"):
        manager.register(make_skill(version=version))


@pytest.mark.parametrize("tool_names", [(), ("Repo.Read",), ("repo.read", "repo.read")])
def test_invalid_tool_lists_are_rejected(tool_names):
    manager = SkillManager()
    with pytest.raises(SkillError):
        manager.register(make_skill(tool_names=tool_names))


def test_invalid_capability_and_permission_are_rejected():
    manager = SkillManager()
    with pytest.raises(SkillError, match="Capability"):
        manager.register(make_skill(required_capabilities=("Repository Read",)))
    with pytest.raises(SkillError, match="permission"):
        manager.register(make_skill(permission="external"))


def test_skill_manager_does_not_run_or_register_executable_handlers():
    manager = SkillManager()
    spec = make_skill()
    manager.register(spec)
    snapshot = manager.list_skills()[0]
    assert not hasattr(snapshot, "handler")
    assert not hasattr(snapshot, "execute")



@pytest.mark.parametrize("granted", ["repository.read", ["Invalid Capability"], None])
def test_invalid_granted_capabilities_fail_closed(granted):
    manager = SkillManager()
    manager.register(make_skill())
    manager.enable("code_review")
    with pytest.raises(SkillError, match="capabilities"):
        manager.authorize_tool(
            "code_review", "repo.read", granted_capabilities=granted
        )
