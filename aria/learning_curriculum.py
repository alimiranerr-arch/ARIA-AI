"""Validation helpers for ARIA's declarative video-learning curriculum.

This validates source metadata and batch structure only. It does not download,
watch, transcribe, or learn from media.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


class CurriculumError(ValueError):
    """Raised when curriculum data is malformed or unsafe to accept."""


def load_curriculum(path: str | Path) -> dict[str, Any]:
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
    """Validate target arithmetic, unique sources, evidence, and learning batches."""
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

    policy = data.get("learning_policy")
    if not isinstance(policy, dict):
        raise CurriculumError("learning_policy must be an object")
    if policy.get("languages_per_turn") != 2 or policy.get("videos_per_language_per_turn") != 4:
        raise CurriculumError("Each learning turn must cover exactly 2 languages and 4 videos per language")

    courses = data.get("courses")
    if not isinstance(courses, list):
        raise CurriculumError("courses must be a list")
    seen_urls: set[str] = set()
    course_by_url: dict[str, dict[str, Any]] = {}
    verified_urls: set[str] = set()
    verified_language_counts: dict[str, int] = {}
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
        course_by_url[url] = course
        if course.get("source_metadata_verified") is True:
            verified_urls.add(url)
            verified_language_counts[language] = verified_language_counts.get(language, 0) + 1
        elif course.get("learning_status") == "completed":
            raise CurriculumError("A course cannot be completed before source metadata is verified")
        if course.get("content_ingestion_status") == "ingested" and course.get(
            "source_metadata_verified"
        ) is not True:
            raise CurriculumError("Media ingestion requires verified source metadata")

    batches = data.get("learning_batches", [])
    if not isinstance(batches, list):
        raise CurriculumError("learning_batches must be a list")
    batch_ids: set[str] = set()
    for batch in batches:
        if not isinstance(batch, dict):
            raise CurriculumError("Each learning batch must be an object")
        batch_id = batch.get("batch_id")
        if not isinstance(batch_id, str) or not batch_id or batch_id in batch_ids:
            raise CurriculumError("Each batch needs a unique non-empty batch_id")
        batch_ids.add(batch_id)
        grouped = batch.get("languages")
        if not isinstance(grouped, list) or len(grouped) != 2:
            raise CurriculumError("Each batch must contain exactly 2 languages")
        names: set[str] = set()
        batch_urls: set[str] = set()
        for group in grouped:
            if not isinstance(group, dict):
                raise CurriculumError("Each language batch must be an object")
            name, urls = group.get("language"), group.get("video_urls")
            if not isinstance(name, str) or not name or name in names:
                raise CurriculumError("A batch must contain 2 distinct language names")
            names.add(name)
            if not isinstance(urls, list) or len(urls) != 4:
                raise CurriculumError("Each language must have exactly 4 videos per batch")
            if any(url not in seen_urls for url in urls):
                raise CurriculumError("Batch videos must reference registered course URLs")
            for url in urls:
                course = course_by_url[url]
                if course.get("source_metadata_verified") is not True:
                    raise CurriculumError("Batch videos require verified source metadata")
                if course.get("language") != name:
                    raise CurriculumError("Batch video language must match its registered course language")
            if len(set(urls)) != 4 or batch_urls.intersection(urls):
                raise CurriculumError("Batch videos must be distinct")
            batch_urls.update(urls)

    data["_validation_summary"] = {
        "registered_courses": len(courses),
        "distinct_urls": len(seen_urls),
        "verified_tutorials_by_language": verified_language_counts,
        "learning_batches": len(batches),
        "target_verified_tutorial_urls": expected_total,
        "target_reached": len(verified_urls) >= expected_total
        and len(verified_language_counts) >= languages
        and all(count >= per_language for count in verified_language_counts.values()),
    }
