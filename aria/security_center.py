"""Central, fail-closed policy controls for trusted ARIA tool execution.

This policy layer is optional and supplements (never replaces) kernel allowlisting
and action-specific approval. It stores policy metadata only; it executes no code.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from threading import RLock
from types import MappingProxyType
from typing import Mapping, TYPE_CHECKING

if TYPE_CHECKING:
    from aria.agent_kernel import ToolSpec


class SecurityPolicyDenied(PermissionError):
    """A central security policy denied a tool invocation."""


class SecurityDecision(str, Enum):
    ALLOW = "allow"
    DENY = "deny"


@dataclass(frozen=True)
class ToolSecurityPolicy:
    tool_name: str
    decision: SecurityDecision
    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.tool_name, str) or not self.tool_name or len(self.tool_name) > 64:
            raise ValueError("tool_name must be a non-empty identifier")
        if not isinstance(self.decision, SecurityDecision):
            raise TypeError("decision must be a SecurityDecision")
        if not isinstance(self.reason, str) or not self.reason.strip() or len(self.reason) > 256:
            raise ValueError("reason must contain 1 to 256 characters")


@dataclass(frozen=True)
class SecuritySnapshot:
    locked_down: bool
    policies: Mapping[str, ToolSecurityPolicy]
    revision: int


class SecurityCenter:
    """Thread-safe policy registry with a global lockdown switch."""

    def __init__(self, *, locked_down: bool = False) -> None:
        if type(locked_down) is not bool:
            raise TypeError("locked_down must be a boolean")
        self._locked_down = locked_down
        self._policies: dict[str, ToolSecurityPolicy] = {}
        self._revision = 0
        self._lock = RLock()

    @property
    def snapshot(self) -> SecuritySnapshot:
        with self._lock:
            return SecuritySnapshot(
                self._locked_down,
                MappingProxyType(dict(self._policies)),
                self._revision,
            )

    def set_lockdown(self, enabled: bool) -> int:
        if type(enabled) is not bool:
            raise TypeError("enabled must be a boolean")
        with self._lock:
            if self._locked_down != enabled:
                self._locked_down = enabled
                self._revision += 1
            return self._revision

    def set_policy(self, policy: ToolSecurityPolicy) -> int:
        if not isinstance(policy, ToolSecurityPolicy):
            raise TypeError("policy must be a ToolSecurityPolicy")
        with self._lock:
            self._policies[policy.tool_name] = policy
            self._revision += 1
            return self._revision

    def remove_policy(self, tool_name: str) -> int:
        if not isinstance(tool_name, str) or not tool_name:
            raise ValueError("tool_name must be non-empty")
        with self._lock:
            if tool_name in self._policies:
                del self._policies[tool_name]
                self._revision += 1
            return self._revision

    def authorize(self, spec: ToolSpec) -> None:
        name = getattr(spec, "name", None)
        permission = getattr(getattr(spec, "permission", None), "value", None)
        if not isinstance(name, str) or not name:
            raise TypeError("spec must describe a registered tool")
        with self._lock:
            lockdown = self._locked_down
            policy = self._policies.get(name)
            revision = self._revision
        if lockdown:
            raise SecurityPolicyDenied("Security Center is in global lockdown")
        if policy is not None and policy.decision is SecurityDecision.DENY:
            raise SecurityPolicyDenied(policy.reason)
        # Explicit allow rules cannot downgrade the kernel's permission tier.
        if permission not in {"read_only", "workspace", "external"}:
            raise SecurityPolicyDenied("Tool permission tier is not recognized")
