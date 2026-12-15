import pytest

from aria.code_evaluation import (
    EvaluationError, REVIEW_CATEGORIES, evaluate_submission,
)


def task(language="Python"):
    return {
        "task_id": "py-001" if language == "Python" else "js-001",
        "language": language,
        "acceptance_criteria": ["Handles valid input", "Rejects invalid input"],
    }


def full_evidence():
    return {
        "sandbox_result": {
            "backend_attested": True, "exit_code": 0,
            "timed_out": False, "resource_limited": False,
        },
        "test_result": {"passed": True, "tests_run": 4, "report_id": "run-123"},
        "criterion_evidence": {"criterion_1": True, "criterion_2": True},
        "mastery_percent": 85,
        "professional_review": {name: 100 for name in REVIEW_CATEGORIES},
    }


def evaluate(language="Python", source="def convert(value):\n    return value * 100\n", **overrides):
    evidence = full_evidence()
    evidence.update(overrides)
    return evaluate_submission(task=task(language), source=source, **evidence)


def test_complete_python_evidence_passes():
    result = evaluate()
    assert result.passed is True
    assert result.blockers == ()
    assert result.analysis.valid_syntax is True


def test_missing_sandbox_evidence_blocks():
    result = evaluate(sandbox_result=None)
    assert not result.passed
    assert any("Sandbox execution evidence" in item for item in result.blockers)


def test_unattested_sandbox_blocks():
    sandbox = full_evidence()["sandbox_result"]
    sandbox["backend_attested"] = False
    result = evaluate(sandbox_result=sandbox)
    assert any("attestation" in item for item in result.blockers)


def test_failed_tests_block():
    result = evaluate(test_result={"passed": False, "tests_run": 4, "report_id": "run-2"})
    assert any("Automated tests did not pass" in item for item in result.blockers)


def test_zero_tests_block():
    result = evaluate(test_result={"passed": True, "tests_run": 0, "report_id": "run-3"})
    assert any("At least one executed" in item for item in result.blockers)


def test_missing_acceptance_criterion_evidence_blocks():
    result = evaluate(criterion_evidence={"criterion_1": True})
    assert any("criterion_2" in item for item in result.blockers)


@pytest.mark.parametrize("score", [79, 101, True, None])
def test_invalid_mastery_blocks(score):
    result = evaluate(mastery_percent=score)
    assert any("Mastery assessment" in item for item in result.blockers)


def test_professional_categories_must_each_be_exactly_100():
    review = {name: 100 for name in REVIEW_CATEGORIES}
    review[REVIEW_CATEGORIES[0]] = 99
    result = evaluate(professional_review=review)
    assert any(REVIEW_CATEGORIES[0] in item for item in result.blockers)


def test_python_syntax_error_blocks():
    result = evaluate(source="def broken(:\n pass")
    assert not result.passed
    assert result.analysis.valid_syntax is False


def test_javascript_is_blocked_without_full_parser():
    result = evaluate(
        language="JavaScript",
        source="function convert(value) { return value * 100; }",
    )
    assert not result.passed
    assert result.analysis.valid_syntax is None
    assert any("full parser" in item for item in result.blockers)


def test_unsupported_language_is_rejected():
    data = task("Python")
    data["language"] = "Rust"
    with pytest.raises(EvaluationError, match="Python or JavaScript"):
        evaluate_submission(
            task=data, source="x = 1", **full_evidence()
        )
