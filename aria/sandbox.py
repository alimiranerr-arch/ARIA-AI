"""Fail-closed contract for executing generated code in an external sandbox.

This module never invokes subprocess, shell, Docker, or host execution. A trusted
isolated backend must be injected and must attest that the requested controls
were applied. Missing isolation guarantees fail closed.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class SandboxError(RuntimeError):
    """Raised when sandbox policy or backend evidence is insufficient."""


@dataclass(frozen=True)
class SandboxPolicy:
    language: str
    timeout_seconds: int = 10
    memory_limit_mb: int = 256
    cpu_limit_percent: int = 50
    process_limit: int = 32
    output_limit_bytes: int = 64_000
    network_enabled: bool = False
    non_root: bool = True
    read_only_base: bool = True
    ephemeral_workspace: bool = True
    host_secrets_mounted: bool = False

    def validate(self) -> None:
        if self.language not in {"Python", "JavaScript"}:
            raise SandboxError("No sandbox profile exists for this language")
        limits = (
            (self.timeout_seconds, 1, 60, "timeout_seconds"),
            (self.memory_limit_mb, 64, 2048, "memory_limit_mb"),
            (self.cpu_limit_percent, 1, 100, "cpu_limit_percent"),
            (self.process_limit, 1, 128, "process_limit"),
            (self.output_limit_bytes, 1024, 1_000_000, "output_limit_bytes"),
        )
        for value, minimum, maximum, name in limits:
            if type(value) is not int or not minimum <= value <= maximum:
                raise SandboxError(f"{name} must be an integer from {minimum} to {maximum}")
        if self.network_enabled or not self.non_root or not self.read_only_base:
            raise SandboxError("Sandbox must disable network, use non-root, and protect its base image")
        if not self.ephemeral_workspace or self.host_secrets_mounted:
            raise SandboxError("Sandbox must use an ephemeral workspace without host secrets")


class IsolatedSandboxBackend(Protocol):
    def execute(self, *, source: str, policy: SandboxPolicy) -> dict: ...


@dataclass(frozen=True)
class SandboxResult:
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool
    resource_limited: bool
    backend_attested: bool


class SandboxedCodeExecutor:
    """Delegate execution only to a backend that attests required isolation."""

    def __init__(self, backend: IsolatedSandboxBackend) -> None:
        if not callable(getattr(backend, "execute", None)):
            raise SandboxError("An isolated sandbox backend is required")
        self.backend = backend

    def run(self, *, source: str, policy: SandboxPolicy) -> SandboxResult:
        if not isinstance(source, str) or not source.strip():
            raise SandboxError("Source must be non-empty text")
        if len(source) > 100_000:
            raise SandboxError("Source exceeds the 100 KB limit")
        if not isinstance(policy, SandboxPolicy):
            raise SandboxError("A validated SandboxPolicy is required")
        policy.validate()
        raw = self.backend.execute(source=source, policy=policy)
        if not isinstance(raw, dict):
            raise SandboxError("Sandbox backend returned an invalid result")
        required = {
            "exit_code": int, "stdout": str, "stderr": str, "timed_out": bool,
            "resource_limited": bool, "network_disabled": bool, "non_root": bool,
            "read_only_base": bool, "ephemeral_workspace": bool,
            "host_secrets_mounted": bool,
        }
        for key, expected in required.items():
            if type(raw.get(key)) is not expected:
                raise SandboxError(f"Sandbox backend omitted valid attestation: {key}")
        if (
            raw["network_disabled"] is not True or raw["non_root"] is not True
            or raw["read_only_base"] is not True
            or raw["ephemeral_workspace"] is not True
            or raw["host_secrets_mounted"] is not False
        ):
            raise SandboxError("Sandbox isolation attestation failed")
        if len(raw["stdout"].encode("utf-8")) > policy.output_limit_bytes:
            raise SandboxError("Sandbox stdout exceeded configured output limit")
        if len(raw["stderr"].encode("utf-8")) > policy.output_limit_bytes:
            raise SandboxError("Sandbox stderr exceeded configured output limit")
        return SandboxResult(
            exit_code=raw["exit_code"], stdout=raw["stdout"], stderr=raw["stderr"],
            timed_out=raw["timed_out"], resource_limited=raw["resource_limited"],
            backend_attested=True,
        )
