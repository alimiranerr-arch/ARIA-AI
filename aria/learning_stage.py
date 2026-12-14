"""Stage gates for ARIA's repeatable two-language learning routine.

A stage cannot pass until both languages have four verified, ingested sources,
language-specific validation, a passed assessment, a professional-quality
review, and passing automated tests. This records evidence; it does not ingest
media or execute untrusted tutorial code.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class StageError(ValueError):
    """Raised when a learning stage is incomplete or malformed."""


PROFESSIONAL_REVIEW_ITEMS = (
    "language_specification_coverage",
    "idiomatic_code_quality",
    "error_handling_and_edge_cases",
    "testing_and_debugging",
    "documentation_and_maintainability",
)


@dataclass(frozen=True)
class LanguageGate:
    language: str
    verified_video_urls: tuple[str, ...]
    media_ingested: bool
    language_validation_passed: bool
    assessment_percent: int
    professional_review: dict[str, bool]
    automated_tests_passed: bool


@dataclass(frozen=True)
class StageReport:
    stage_id: str
    passed: bool
    languages_passed: tuple[str, ...]
    blockers: tuple[str, ...]


def evaluate_stage(stage_id: str, gates: list[dict[str, Any]]) -> StageReport:
    """Evaluate exactly two language gates; never infer missing evidence."""
    if not isinstance(stage_id, str) or not stage_id.strip():
        raise StageError("stage_id is required")
    if not isinstance(gates, list) or len(gates) != 2:
        raise StageError("Every stage must contain exactly two language gates")

    names: set[str] = set()
    passed: list[str] = []
    blockers: list[str] = []
    all_urls: set[str] = set()

    for gate in gates:
        if not isinstance(gate, dict):
            raise StageError("Each language gate must be an object")
        language = gate.get("language")
        if not isinstance(language, str) or not language.strip() or language in names:
            raise StageError("A stage requires two distinct language names")
        names.add(language)
        prefix = f"{language}: "
        urls = gate.get("verified_video_urls")
        if not isinstance(urls, list) or len(urls) != 4 or not all(
            isinstance(url, str) and url.startswith("https://") for url in urls
        ) or len(set(urls)) != 4 or all_urls.intersection(urls):
            blockers.append(prefix + "four distinct verified video URLs are required")
        else:
            all_urls.update(urls)

        if gate.get("media_ingested") is not True:
            blockers.append(prefix + "all four videos must be ingested and assessed")
        if gate.get("language_validation_passed") is not True:
            blockers.append(prefix + "language-specific validation has not passed")
        score = gate.get("assessment_percent")
        if type(score) is not int or not 0 <= score <= 100 or score < 80:
            blockers.append(prefix + "mastery assessment must be at least 80%")

        review = gate.get("professional_review")
        if not isinstance(review, dict) or any(review.get(item) is not True for item in PROFESSIONAL_REVIEW_ITEMS):
            blockers.append(prefix + "professional review checklist is incomplete")
        if gate.get("automated_tests_passed") is not True:
            blockers.append(prefix + "automated tests have not passed")

        if not any(item.startswith(prefix) for item in blockers):
            passed.append(language)

    return StageReport(stage_id, len(passed) == 2, tuple(passed), tuple(blockers))
