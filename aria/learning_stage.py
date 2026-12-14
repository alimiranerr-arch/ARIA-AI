"""Evidence-based gates for ARIA's repeatable two-language learning stages."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse


class StageError(ValueError):
    """Raised when stage input is structurally invalid."""


PROFESSIONAL_REVIEW_ITEMS = (
    "language_specification_coverage",
    "idiomatic_code_quality",
    "error_handling_and_edge_cases",
    "testing_and_debugging",
    "documentation_and_maintainability",
)
PASS_PERCENT = 80


@dataclass(frozen=True)
class StageReport:
    stage_id: str
    passed: bool
    languages_passed: tuple[str, ...]
    blockers: tuple[str, ...]


def _valid_video_url(value: Any) -> bool:
    if not isinstance(value, str) or len(value) > 500:
        return False
    parsed = urlparse(value)
    return (
        parsed.scheme == "https"
        and parsed.hostname in {"youtube.com", "www.youtube.com", "youtu.be", "m.youtube.com"}
        and bool(parsed.path.strip("/"))
    )


def evaluate_stage(stage_id: str, gates: list[dict[str, Any]]) -> StageReport:
    """Require two languages; four distinct verified YouTube sources per language;
    ingestion, language validation, mastery >=80%, five professional rubric scores
    >=80%, and automated tests. Missing evidence always blocks completion.
    """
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
        before = len(blockers)

        urls = gate.get("verified_video_urls")
        if (
            not isinstance(urls, list) or len(urls) != 4
            or not all(_valid_video_url(url) for url in urls)
            or len(set(urls)) != 4 or bool(all_urls.intersection(urls))
        ):
            blockers.append(prefix + "four distinct verified YouTube URLs are required")
        else:
            all_urls.update(urls)

        if gate.get("media_ingested") is not True:
            blockers.append(prefix + "all four videos must be ingested and assessed")
        if gate.get("language_validation_passed") is not True:
            blockers.append(prefix + "language-specific validation has not passed")

        score = gate.get("assessment_percent")
        if type(score) is not int or not PASS_PERCENT <= score <= 100:
            blockers.append(prefix + "mastery assessment must be at least 80%")

        review = gate.get("professional_review")
        if not isinstance(review, dict):
            blockers.append(prefix + "professional review scores are missing")
        else:
            for item in PROFESSIONAL_REVIEW_ITEMS:
                value = review.get(item)
                if type(value) is not int or not PASS_PERCENT <= value <= 100:
                    blockers.append(prefix + f"professional review '{item}' must score at least 80%")

        if gate.get("automated_tests_passed") is not True:
            blockers.append(prefix + "automated tests have not passed")

        if len(blockers) == before:
            passed.append(language)

    return StageReport(stage_id, len(passed) == 2, tuple(passed), tuple(blockers))
