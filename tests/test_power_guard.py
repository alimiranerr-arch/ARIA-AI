import pytest

from aria.power_guard import PowerGuard, PowerGuardError, PowerState


def test_power_loss_immediately_enters_maintenance_and_exposes_fallback():
    guard = PowerGuard(fallback_url="https://alimiranerr-arch.github.io/ARIA-AI/")
    state = guard.power_lost()
    assert state.state is PowerState.MAINTENANCE
    assert state.fallback_url == "https://alimiranerr-arch.github.io/ARIA-AI/"
    assert "maintenance" in state.maintenance_message.lower()


def test_power_return_requires_all_health_checks_before_online():
    guard = PowerGuard(required_checks=("api", "database"))
    guard.power_lost()
    assert guard.power_restored().state is PowerState.RECOVERING
    assert guard.record_check("api", True).state is PowerState.RECOVERING
    assert guard.record_check("database", True).state is PowerState.ONLINE


def test_failed_health_check_enters_safe_mode_until_explicit_retry():
    guard = PowerGuard(required_checks=("api", "database"))
    guard.power_lost()
    guard.power_restored()
    assert guard.record_check("api", False).state is PowerState.SAFE_MODE
    with pytest.raises(PowerGuardError):
        guard.record_check("database", True)
    assert guard.retry_recovery().state is PowerState.RECOVERING


def test_invalid_transition_and_unknown_check_are_rejected():
    guard = PowerGuard()
    with pytest.raises(PowerGuardError):
        guard.power_restored()
    guard.power_lost()
    guard.power_restored()
    with pytest.raises(PowerGuardError):
        guard.record_check("unknown", True)


def test_configuration_is_validated():
    with pytest.raises(PowerGuardError):
        PowerGuard(required_checks=("api", "api"))
    with pytest.raises(PowerGuardError):
        PowerGuard(fallback_url="http://example.com")
