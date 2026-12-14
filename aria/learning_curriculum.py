"""Validation helpers for ARIA's declarative video-learning curriculum.

This module validates curriculum metadata only. It does not download, watch,
transcribe, or learn from media.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


class CurriculumError(ValueError):
    """Raised when curriculum data is malformed or unsafe to accept."""


def load_curriculum(path: str | Path) -> dict[str, Any]:
    """Load a UTF-8 JSON curriculum file and validate its structure."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise CurriculumError("Curriculum could not be read as valid UTF-8 JSON") from exc
    validate_curriculum(data)
    return data


def _is_youtube_url(value: Any) -> bool:
    if not isinstance(value, str) or len(value) > 500:
        return False
    parsed = urlparse(value)
    host = (parsed.hostname or "").lower()
    return parsed.scheme == "https" and host in {
        "youtube.com", "www.youtube.com", "youtu.be", "m.youtube.com"
    } and bool(parsed.path.strip("/"))


def validate_curriculum(data: Any) -> None:
    """Validate target arithmetic, course metadata, and evidence status."""
    if not isinstance(data, dict):
        raise CurriculumError("Curriculum root must be an object")

    targets = data.get("curriculum_targets")
    if not isinstance(targets, dict):
        raise CurriculumError("curriculum_targets must be an object")
    languages = targets.get("programming_languages")
    per_language = targets.get("tutorials_per_language")
    expected_total = targets.get("target_verified_tutorial_urls")
    if any(type(value) is not int or value <= 0 for value in
           (languages, per_language, expected_total)):
        raise CurriculumError("Curriculum targets must be positive integers")
    if languages * per_language != expected_total:
        raise CurriculumError("Tutorial target must equal languages × tutorials per language")

    courses = data.get("courses")
    if not isinstance(courses, list):
        raise CurriculumError("courses must be a list")

    seen_urls: set[str] = set()
    seen_language_counts: dict[str, int] = {}\n    verified_urls: set[str] = set()
    for index, course in enumerate(courses):
        if not isinstance(course, dict):
            raise CurriculumError(f"Course {index} must be an object")
        language = course.get("language")
        if not isinstance(language, str) or not language.strip():
            raise CurriculumError(f"Course {index} is missing its language")
        url = course.get("source_url")
        if not _is_youtube_url(url):
            raise CurriculumError(f"Course {index} must have a valid HTTPS YouTube URL")
        if url in seen_urls:
            raise CurriculumError("Duplicate tutorial URLs are not allowed")
        seen_urls.add(url)

        if course.get("source_metadata_verified") is True:
            seen_language_counts[language] = seen_language_counts.get(language, 0) + 1
        elif course.get("learning_status") == "completed":
            raise CurriculumError("A course cannot be completed before source metadata is verified")

        if course.get("content_ingestion_status") == "ingested" and course.get(
            "source_metadata_verified"
        ) is not True:
            raise CurriculumError("Media ingestion requires verified source metadata")

    # Keep this diagnostic separate from validation: a partial curriculum is valid
    # during setup and must never be represented as a completed 600-link catalogue.
    data["_validation_summary"] = {
        "registered_courses": len(courses),
        "distinct_urls": len(seen_urls),
        "verified_tutorials_by_language": seen_language_counts,
        "target_verified_tutorial_urls": expected_total,
        "target_reached": len(seen_urls) >= expected_total
        and all(seen_language_counts.get(name, 0) >= per_language
                for name in {course["language"] for course in courses}),
    }
