"""Metadata-only skill catalogue for ARIA.

A skill groups trusted, already-registered tool identifiers. It never imports
modules, evaluates model output, executes code, or grants tool permissions.
The AgentKernel remains the final authorization boundary for every invocation.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from threading import RLock
from typing import Iterable

from aria.agent_kernel import PermissionTier


_SKILL_NAME = re.compile(r"^[a-z][a-z0-9_.-]{0,63}$")
_TOOL_NAME = re.compile(r"^[a-z][a-z0-9_.-]{0,63}$")
_CAPABILITY = re.compile(r"^[a-z][a-z0-9_.:-]{0,63}$")


@dataclass(frozen=True)
class SkillSpec:
    """Declarative skill metadata; no executable code is stored here."""

    name: str
    version: str
    description: str
    tool_names: tuple[str, ...]
    required_capabilities: tuple[str, ...] = ()
    permission: PermissionTier = PermissionTier.READ_ONLY
    enabled_by_default: bool = False


@dataclass(frozen=True)
class SkillSnapshot:
    name: str
    version: str
    description: str
    tool_names: tuple[str, ...]
    required_capabilities: tuple[str, ...]
    permission: PermissionTier
    enabled: bool


class SkillError(ValueError):
    """Raised when a skill is invalid, unavailable, or not authorized."""


class SkillManager:
    """Thread-safe allowlist for skill metadata and capability checks."""

    def __init__(self) -> None:
        self._skills: dict[str, SkillSpec] = {}
        self._enabled: set[str] = set()
        self._lock = RLock()

    @staticmethod
    def _validate(spec: SkillSpec) -> None:
        if not isinstance(spec, SkillSpec):
            raise SkillError("A SkillSpec instance is required")
        if not isinstance(spec.name, str) or not _SKILL_NAME.fullmatch(spec.name):
            raise SkillError("Skill name must be a lowercase identifier")
        if not isinstance(spec.version, str) or not re.fullmatch(
            r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", spec.version
        ):
            raise SkillError("Skill version must use MAJOR.MINOR.PATCH format")
        if not isinstance(spec.description, str) or not spec.description.strip() or len(spec.description) > 512:
            raise SkillError("Skill description must contain 1 to 512 characters")
        if not isinstance(spec.tool_names, tuple) or not spec.tool_names:
            raise SkillError("A skill must declare at least one tool name")
        if any(not isinstance(name, str) or not _TOOL_NAME.fullmatch(name) for name in spec.tool_names):
            raise SkillError("Skill tool names must be lowercase identifiers")
        if len(set(spec.tool_names)) != len(spec.tool_names):
            raise SkillError("Skill tool names cannot contain duplicates")
        if not isinstance(spec.required_capabilities, tuple):
            raise SkillError("Required capabilities must be a tuple")
        if any(
            not isinstance(capability, str) or not _CAPABILITY.fullmatch(capability)
            for capability in spec.required_capabilities
        ):
            raise SkillError("Capability identifiers must be lowercase identifiers")
        if len(set(spec.required_capabilities)) != len(spec.required_capabilities):
            raise SkillError("Required capabilities cannot contain duplicates")
        if not isinstance(spec.permission, PermissionTier):
            raise SkillError("Skill permission must be a PermissionTier")
        if type(spec.enabled_by_default) is not bool:
            raise SkillError("enabled_by_default must be a boolean")

    def register(self, spec: SkillSpec) -> None:
        """Register metadata only; skills are disabled unless explicitly opted in."""
        self._validate(spec)
        with self._lock:
            if spec.name in self._skills:
                raise SkillError(f"Skill already registered: {spec.name}")
            self._skills[spec.name] = spec
            if spec.enabled_by_default:
                self._enabled.add(spec.name)

    def enable(self, name: str) -> None:
        with self._lock:
            if name not in self._skills:
                raise SkillError("Skill is not registered")
            self._enabled.add(name)

    def disable(self, name: str) -> None:
        with self._lock:
            if name not in self._skills:
                raise SkillError("Skill is not registered")
            self._enabled.discard(name)

    def list_skills(self) -> tuple[SkillSnapshot, ...]:
        with self._lock:
            return tuple(
                SkillSnapshot(
                    name=spec.name,
                    version=spec.version,
                    description=spec.description,
                    tool_names=spec.tool_names,
                    required_capabilities=spec.required_capabilities,
                    permission=spec.permission,
                    enabled=spec.name in self._enabled,
                )
                for spec in sorted(self._skills.values(), key=lambda item: item.name)
            )

    def authorize_tool(
        self,
        skill_name: str,
        tool_name: str,
        *,
        granted_capabilities: Iterable[str] = (),
    ) -> SkillSnapshot:
        """Check skill-level allowlisting only; kernel approval is still mandatory."""
        with self._lock:
            spec = self._skills.get(skill_name)
            if spec is None:
                raise SkillError("Skill is not registered")
            if skill_name not in self._enabled:
                raise SkillError("Skill is disabled")
            if tool_name not in spec.tool_names:
                raise SkillError("Tool is not declared by this skill")
            if isinstance(granted_capabilities, (str, bytes)):
                raise SkillError("Granted capabilities must be an iterable of identifiers")
            try:
                granted_items = tuple(granted_capabilities)
            except TypeError as exc:
                raise SkillError("Granted capabilities must be iterable") from exc
            if any(
                not isinstance(item, str) or not _CAPABILITY.fullmatch(item)
                for item in granted_items
            ):
                raise SkillError("Granted capabilities must be valid lowercase identifiers")
            granted = set(granted_items)
            missing = set(spec.required_capabilities) - granted
            if missing:
                raise SkillError("Required skill capabilities have not been granted")
            return SkillSnapshot(
                name=spec.name,
                version=spec.version,
                description=spec.description,
                tool_names=spec.tool_names,
                required_capabilities=spec.required_capabilities,
                permission=spec.permission,
                enabled=True,
            )
