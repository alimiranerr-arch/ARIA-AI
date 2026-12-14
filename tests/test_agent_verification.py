import pytest

from aria.verification import (
    VerificationError, VerificationOperator, VerificationRule, verify_result,
)


def rule(rule_id, path, operator, expected=None):
    return VerificationRule(rule_id, path, operator, expected)


def test_verifier_checks_nested_values_and_array_indexes():
    report = verify_result(
        {"status": "ready", "items": [{"name": "ARIA"}]},
        (
            rule("status", ("status",), VerificationOperator.EQUALS, "ready"),
            rule("first_item", ("items", 0, "name"), VerificationOperator.EQUALS, "ARIA"),
            rule("has_items", ("items",), VerificationOperator.NON_EMPTY),
        ),
    )
    assert report.passed
    assert report.failed_count == 0
    assert len(report.checks) == 3


def test_verifier_reports_missing_paths_without_throwing():
    report = verify_result({}, (
        rule("present", ("result",), VerificationOperator.EXISTS),
    ))
    assert not report.passed
    assert report.failed_count == 1
    assert report.checks[0].message == "Check failed"


@pytest.mark.parametrize(
    "value,expected",
    [(True, "boolean"), (3, "integer"), (3.5, "number"),
     ("text", "string"), ([], "array"), ({}, "object"), (None, "null")],
)
def test_verifier_distinguishes_json_types(value, expected):
    report = verify_result(
        {"value": value},
        (rule("type", ("value",), VerificationOperator.TYPE_IS, expected),),
    )
    assert report.passed


def test_equals_does_not_confuse_boolean_and_integer():
    report = verify_result(
        {"value": True},
        (rule("strict", ("value",), VerificationOperator.EQUALS, 1),),
    )
    assert not report.passed


def test_contains_and_numeric_boundaries():
    report = verify_result(
        {"text": "ARIA Agent", "items": ["a", "b"], "score": 9},
        (
            rule("text", ("text",), VerificationOperator.CONTAINS, "Agent"),
            rule("item", ("items",), VerificationOperator.CONTAINS, "b"),
            rule("score", ("score",), VerificationOperator.GREATER_THAN, 8),
            rule("upper", ("score",), VerificationOperator.LESS_THAN, 10),
        ),
    )
    assert report.passed


def test_failed_check_does_not_hide_other_results():
    report = verify_result(
        {"a": 1, "b": "ok"},
        (
            rule("a", ("a",), VerificationOperator.EQUALS, 2),
            rule("b", ("b",), VerificationOperator.EQUALS, "ok"),
        ),
    )
    assert not report.passed
    assert [check.passed for check in report.checks] == [False, True]


@pytest.mark.parametrize("rules", [(), [], (object(),)])
def test_invalid_rule_collections_are_rejected(rules):
    with pytest.raises(VerificationError):
        verify_result({}, rules)


def test_duplicate_rule_ids_are_rejected():
    duplicate = rule("same", (), VerificationOperator.EXISTS)
    with pytest.raises(VerificationError, match="unique"):
        verify_result({}, (duplicate, duplicate))


def test_invalid_paths_operators_and_expected_values_are_rejected():
    with pytest.raises(VerificationError, match="path"):
        verify_result({}, (rule("bad", ("x", -1), VerificationOperator.EXISTS),))
    with pytest.raises(VerificationError, match="operator"):
        verify_result({}, (VerificationRule("bad", (), "equals", 1),))
    with pytest.raises(VerificationError, match="finite"):
        verify_result({}, (rule("bad", (), VerificationOperator.GREATER_THAN, float("nan")),))


def test_non_empty_rejects_empty_values():
    report = verify_result(
        {"empty": "", "array": [], "object": {}},
        (
            rule("text", ("empty",), VerificationOperator.NON_EMPTY),
            rule("array", ("array",), VerificationOperator.NON_EMPTY),
            rule("object", ("object",), VerificationOperator.NON_EMPTY),
        ),
    )
    assert not report.passed
    assert report.failed_count == 3
