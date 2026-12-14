"""Deterministic, non-executable result checks for ARIA Agent Mode.

Verification rules are declarative data, never Python expressions or model-
generated code. This module checks bounded JSON-like tool results only.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from typing import Any, Mapping


class VerificationOperator(str, Enum):
    EXISTS = "exists"
    EQUALS = "equals"
    CONTAINS = "contains"
    TYPE_IS = "type_is"
    NON_EMPTY = "non_empty"
    GREATER_THAN = "greater_than"
    LESS_THAN = "less_than"


@dataclass(frozen=True)
class VerificationRule:
    rule_id: str
    path: tuple[str | int, ...]
    operator: VerificationOperator
    expected: Any = None


@dataclass(frozen=True)
class VerificationCheck:
    rule_id: str
    passed: bool
    operator: str
    path: tuple[str | int, ...]
    message: str


@dataclass(frozen=True)
class VerificationReport:
    passed: bool
    checks: tuple[VerificationCheck, ...]

    @property
    def failed_count(self) -> int:
        return sum(not check.passed for check in self.checks)


class VerificationError(ValueError):
    """Raised when a verification rule is malformed."""


_TYPE_NAMES = {"null", "boolean", "integer", "number", "string", "array", "object"}


def _value_type(value: Any) -> str:
    if value is None:
        return "null"
    if type(value) is bool:
        return "boolean"
    if type(value) is int:
        return "integer"
    if type(value) is float:
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, Mapping):
        return "object"
    return "unsupported"


def _resolve_path(value: Any, path: tuple[str | int, ...]) -> tuple[bool, Any]:
    current = value
    for part in path:
        if isinstance(part, str) and isinstance(current, Mapping) and part in current:
            current = current[part]
        elif type(part) is int and isinstance(current, list) and 0 <= part < len(current):
            current = current[part]
        else:
            return False, None
    return True, current


def _validate_rule(rule: VerificationRule) -> None:
    if not isinstance(rule, VerificationRule):
        raise VerificationError("Every check must be a VerificationRule")
    if not isinstance(rule.rule_id, str) or not rule.rule_id or len(rule.rule_id) > 64:
        raise VerificationError("rule_id must contain 1 to 64 characters")
    if not isinstance(rule.path, tuple) or len(rule.path) > 16 or any(
        not ((isinstance(part, str) and part and len(part) <= 128) or
             (type(part) is int and 0 <= part <= 100_000))
        for part in rule.path
    ):
        raise VerificationError("path must be a bounded tuple of object keys or array indexes")
    if not isinstance(rule.operator, VerificationOperator):
        raise VerificationError("operator must be a VerificationOperator")
    if rule.operator is VerificationOperator.TYPE_IS:
        if not isinstance(rule.expected, str) or rule.expected not in _TYPE_NAMES:
            raise VerificationError("type_is expected value must be a supported JSON type name")
    elif rule.operator in {
        VerificationOperator.GREATER_THAN, VerificationOperator.LESS_THAN
    }:
        if type(rule.expected) not in (int, float) or not math.isfinite(rule.expected):
            raise VerificationError("numeric comparisons require a finite number")
    elif rule.operator in {
        VerificationOperator.EQUALS, VerificationOperator.CONTAINS
    }:
        if not (rule.expected is None or type(rule.expected) in (bool, int, float, str)
                or isinstance(rule.expected, (list, dict))):
            raise VerificationError("expected must be JSON-compatible data")
        if isinstance(rule.expected, float) and not math.isfinite(rule.expected):
            raise VerificationError("expected number must be finite")


def verify_result(
    result: Any,
    rules: tuple[VerificationRule, ...],
) -> VerificationReport:
    """Evaluate a bounded set of deterministic checks against a tool result."""
    if not isinstance(rules, tuple) or not rules or len(rules) > 100:
        raise VerificationError("rules must be a tuple containing 1 to 100 checks")
    seen: set[str] = set()
    checks: list[VerificationCheck] = []
    for rule in rules:
        _validate_rule(rule)
        if rule.rule_id in seen:
            raise VerificationError("rule_id values must be unique")
        seen.add(rule.rule_id)
        exists, actual = _resolve_path(result, rule.path)
        passed = False
        if rule.operator is VerificationOperator.EXISTS:
            passed = exists
        elif exists and rule.operator is VerificationOperator.EQUALS:
            passed = type(actual) is type(rule.expected) and actual == rule.expected
        elif exists and rule.operator is VerificationOperator.CONTAINS:
            if isinstance(actual, (str, list, dict)):
                try:
                    passed = rule.expected in actual
                except (TypeError, ValueError):
                    passed = False
        elif exists and rule.operator is VerificationOperator.TYPE_IS:
            passed = _value_type(actual) == rule.expected
        elif exists and rule.operator is VerificationOperator.NON_EMPTY:
            passed = actual is not None and actual != "" and actual != [] and actual != {}
        elif exists and rule.operator is VerificationOperator.GREATER_THAN:
            passed = type(actual) in (int, float) and math.isfinite(actual) and actual > rule.expected
        elif exists and rule.operator is VerificationOperator.LESS_THAN:
            passed = type(actual) in (int, float) and math.isfinite(actual) and actual < rule.expected
        checks.append(VerificationCheck(
            rule_id=rule.rule_id,
            passed=passed,
            operator=rule.operator.value,
            path=rule.path,
            message="Check passed" if passed else "Check failed",
        ))
    return VerificationReport(
        passed=all(check.passed for check in checks),
        checks=tuple(checks),
    )
