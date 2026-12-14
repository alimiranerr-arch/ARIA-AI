"""Power-loss maintenance and guarded recovery state machine.

This module consumes power/health signals supplied by an OS or UPS adapter.
It does not detect mains power loss by itself and does not perform DNS/CDN failover.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from threading import RLock
from types import MappingProxyType
from typing import Mapping


class PowerState(str, Enum):
    ONLINE = "online"
    MAINTENANCE = "maintenance"
    RECOVERING = "recovering"
    SAFE_MODE = "safe_mode"


class PowerGuardError(ValueError):
    """Invalid PowerGuard configuration or transition."""


@dataclass(frozen=True)
class PowerGuardSnapshot:
    state: PowerState
    maintenance_message: str
    fallback_url: str | None
    failed_checks: tuple[str, ...]
    passed_checks: tuple[str, ...]
    revision: int


class PowerGuard:
    """Thread-safe fail-safe state machine for outage and recovery signals."""

    def __init__(
        self,
        *,
        required_checks: tuple[str, ...] = ("api", "database", "storage"),
        maintenance_message: str = (
            "ARIA is temporarily in maintenance mode due to a power or server interruption. "
            "Please try again later."
        ),
        fallback_url: str | None = None,
    ) -> None:
        if not isinstance(required_checks, tuple) or not required_checks:
            raise PowerGuardError("required_checks must be a non-empty tuple")
        if any(not isinstance(item, str) or not item or len(item) > 64 for item in required_checks):
            raise PowerGuardError("check names must be non-empty strings up to 64 characters")
        if len(set(required_checks)) != len(required_checks):
            raise PowerGuardError("required_checks must be unique")
        if not isinstance(maintenance_message, str) or not maintenance_message.strip() or len(maintenance_message) > 500:
            raise PowerGuardError("maintenance_message must contain 1 to 500 characters")
        if fallback_url is not None and (
            not isinstance(fallback_url, str)
            or not fallback_url.startswith("https://")
            or len(fallback_url) > 2048
        ):
            raise PowerGuardError("fallback_url must be an HTTPS URL")
        self.required_checks = required_checks
        self._message = maintenance_message
        self._fallback_url = fallback_url
        self._state = PowerState.ONLINE
        self._passed: set[str] = set()
        self._failed: set[str] = set()
        self._revision = 0
        self._lock = RLock()

    @property
    def snapshot(self) -> PowerGuardSnapshot:
        with self._lock:
            return PowerGuardSnapshot(
                self._state,
                self._message,
                self._fallback_url,
                tuple(sorted(self._failed)),
                tuple(sorted(self._passed)),
                self._revision,
            )

    def power_lost(self) -> PowerGuardSnapshot:
        """Enter maintenance immediately when an external adapter reports outage."""
        with self._lock:
            self._state = PowerState.MAINTENANCE
            self._passed.clear()
            self._failed.clear()
            self._revision += 1
            return self.snapshot

    def power_restored(self) -> PowerGuardSnapshot:
        """Begin health checks; never resume service merely because power returned."""
        with self._lock:
            if self._state not in {PowerState.MAINTENANCE, PowerState.SAFE_MODE}:
                raise PowerGuardError("power restoration is only valid during maintenance or safe mode")
            self._state = PowerState.RECOVERING
            self._passed.clear()
            self._failed.clear()
            self._revision += 1
            return self.snapshot

    def record_check(self, name: str, passed: bool) -> PowerGuardSnapshot:
        if name not in self.required_checks:
            raise PowerGuardError("unknown health check")
        if type(passed) is not bool:
            raise PowerGuardError("passed must be a boolean")
        with self._lock:
            if self._state is not PowerState.RECOVERING:
                raise PowerGuardError("health checks are accepted only while recovering")
            self._passed.discard(name)
            self._failed.discard(name)
            if passed:
                self._passed.add(name)
            else:
                self._failed.add(name)
                self._state = PowerState.SAFE_MODE
            if self._state is PowerState.RECOVERING and len(self._passed) == len(self.required_checks):
                self._state = PowerState.ONLINE
            self._revision += 1
            return self.snapshot

    def retry_recovery(self) -> PowerGuardSnapshot:
        """Explicitly restart checks after a failed recovery; does not force service online."""
        with self._lock:
            if self._state is not PowerState.SAFE_MODE:
                raise PowerGuardError("retry is only valid in safe mode")
            self._state = PowerState.RECOVERING
            self._passed.clear()
            self._failed.clear()
            self._revision += 1
            return self.snapshot
