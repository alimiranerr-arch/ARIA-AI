"""Evidence-based evaluator for ARIA programming practice submissions.

This module evaluates recorded sandbox/test/review evidence. It does not execute
source code, infer missing results, or award professional scores automatically.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from aria.code_intelligence import CodeAnalysis, CodeIntelligenceError, analyze_source

REVIEW_CATEGORIES = (
    "language_specification_coverage",
    "idiomatic_code_quality",
    "error_handling_and_edge_cases",
    "testing_and_debugging",
    "documentation_and_maintainability",
)
SUPPORTED_LANGUAGES = {"python": "Python", "javascript": "JavaScript"}


class EvaluationError(ValueError):
    """Raised when a submission or evidence record is malformed."""


@dataclass(frozen=True)
class TaskEvaluation:
    task_id: str
    language: str
    passed: bool
    blockers: tuple[str, ...]
    analysis: CodeAnalysis


def evaluate_submission(
    *,
    task: dict[str, Any],
    source: str,
    sandbox_result: dict[str, Any] | None,
    test_result: dict[str, Any] | None,
    criterion_evidence: dict[str, bool],
    mastery_percent: int | None,
    professional_review: dict[str, int] | None,
) -> TaskEvaluation:
    """Evaluate one task using explicit execution, test and reviewer evidence.

    A missing or malformed evidence field blocks the task. JavaScript remains
    blocked until a full parser reports valid syntax (analysis.valid_syntax=True).
    """
    if not isinstance(task, dict):
        raise EvaluationError("task must be an object")
    task_id = task.get("task_id")
    language = task.get("language")
    if not isinstance(task_id, str) or not task_id.strip():
        raise EvaluationError("task_id is required")
    if not isinstance(language, str) or language.casefold() not in SUPPORTED_LANGUAGES:
        raise EvaluationError("language must be Python or JavaScript")
    canonical = SUPPORTED_LANGUAGES[language.casefold()]
    try:
        analysis = analyze_source(canonical, source)
    except CodeIntelligenceError as exc:
        raise EvaluationError(str(exc)) from exc

    blockers: list[str] = []
    if analysis.valid_syntax is not True:
        blockers.append("A full parser has not confirmed valid syntax.")

    if not isinstance(sandbox_result, dict):
        blockers.append("Sandbox execution evidence is missing.")
    else:
        if sandbox_result.get("backend_attested") is not True:
            blockers.append("Sandbox backend isolation attestation is missing.")
        if type(sandbox_result.get("exit_code")) is not int or sandbox_result.get("exit_code") != 0:
            blockers.append("Sandbox execution did not exit successfully.")
        if sandbox_result.get("timed_out") is not False:
            blockers.append("Sandbox execution timed out or timeout status is unknown.")
        if sandbox_result.get("resource_limited") is not False:
            blockers.append("Sandbox hit a resource limit or resource status is unknown.")

    if not isinstance(test_result, dict):
        blockers.append("Automated test evidence is missing.")
    else:
        if test_result.get("passed") is not True:
            blockers.append("Automated tests did not pass.")
        count = test_result.get("tests_run")
        if type(count) is not int or count < 1:
            blockers.append("At least one executed automated test must be evidenced.")
        if test_result.get("report_id") is None or not isinstance(test_result.get("report_id"), str) or not test_result["report_id"].strip():
            blockers.append("A test report identifier is required.")

    if not isinstance(criterion_evidence, dict):
        blockers.append("Acceptance-criteria evidence is missing.")
    else:
        criteria = task.get("acceptance_criteria")
        if not isinstance(criteria, list) or not criteria or any(
            not isinstance(item, str) or not item.strip() for item in criteria
        ):
            blockers.append("Task acceptance criteria are malformed.")
        else:
            for index, criterion in enumerate(criteria):
                key = f"criterion_{index + 1}"
                if criterion_evidence.get(key) is not True:
                    blockers.append(f"Acceptance criterion not evidenced: {key} ({criterion})")

    if type(mastery_percent) is not int or not 80 <= mastery_percent <= 100:
        blockers.append("Mastery assessment must be an evidenced integer from 80 to 100.")

    if not isinstance(professional_review, dict):
        blockers.append("Professional review evidence is missing.")
    else:
        for category in REVIEW_CATEGORIES:
            if type(professional_review.get(category)) is not int or professional_review[category] != 100:
                blockers.append(f"Professional review category must be exactly 100%: {category}")

    return TaskEvaluation(task_id, canonical, not blockers, tuple(blockers), analysis)
