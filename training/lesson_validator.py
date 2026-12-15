"""Structural and provenance checks for human-authored lesson drafts.

A passing report is NOT proof that a lesson is factually correct. It only
checks required fields and that each authored item cites cards in its section.
A qualified human must still review meaning and correctness.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

MAX_INPUT_BYTES = 20_000_000
MAX_SECTIONS = 20_000


class LessonValidationError(ValueError):
    """Raised when a lesson draft or validation request is malformed."""


def _text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise LessonValidationError(f"{label} must be non-empty text")
    return value.strip()


def _citations(value: Any, allowed: set[str], label: str) -> list[str]:
    if not isinstance(value, list) or not value:
        raise LessonValidationError(f"{label} must cite at least one source card")
    if any(not isinstance(item, str) or item not in allowed for item in value):
        raise LessonValidationError(f"{label} cites an unknown source card")
    if len(set(value)) != len(value):
        raise LessonValidationError(f"{label} contains duplicate citations")
    return list(value)


def validate_lesson_authoring_scaffold(scaffold: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(scaffold, dict):
        raise LessonValidationError("scaffold must be an object")
    if scaffold.get("schema_version") != 1 or scaffold.get("artifact_type") != "lesson_authoring_scaffold":
        raise LessonValidationError("unsupported lesson scaffold")
    if scaffold.get("status") != "pending_human_authoring":
        raise LessonValidationError("scaffold is not pending human authoring")
    if scaffold.get("training_performed") is not False or scaffold.get("model_weights_modified") is not False:
        raise LessonValidationError("scaffold contains an invalid training state")
    source_id = scaffold.get("source_id")
    if not isinstance(source_id, str) or not source_id.strip():
        raise LessonValidationError("source_id is required")
    sections = scaffold.get("sections")
    if not isinstance(sections, list) or not sections or len(sections) > MAX_SECTIONS:
        raise LessonValidationError("sections must be a non-empty bounded list")

    section_reports = []
    seen_sections = set()
    for index, section in enumerate(sections):
        if not isinstance(section, dict):
            raise LessonValidationError(f"section {index} must be an object")
        section_id = _text(section.get("section_id"), f"section {index} id")
        if section_id in seen_sections:
            raise LessonValidationError("duplicate section id")
        seen_sections.add(section_id)
        raw_source_ids = section.get("source_card_ids")
        if not isinstance(raw_source_ids, list) or not raw_source_ids or any(
            not isinstance(item, str) or not item.strip() for item in raw_source_ids
        ):
            raise LessonValidationError(f"{section_id} has invalid source cards")
        if len(set(raw_source_ids)) != len(raw_source_ids):
            raise LessonValidationError(f"{section_id} has duplicate source cards")
        allowed = set(raw_source_ids)
        interval = section.get("source_interval_ms")
        if not isinstance(interval, dict):
            raise LessonValidationError(f"{section_id} has no source interval")
        start, end = interval.get("start"), interval.get("end")
        if type(start) is not int or type(end) is not int or start < 0 or end < start:
            raise LessonValidationError(f"{section_id} has an invalid source interval")
        quotes = section.get("evidence_quotes")
        if not isinstance(quotes, list) or not quotes:
            raise LessonValidationError(f"{section_id} has no evidence quotes")
        for quote in quotes:
            if not isinstance(quote, dict):
                raise LessonValidationError(f"{section_id} has a malformed evidence quote")
            _text(quote.get("text"), f"{section_id} evidence quote")
            if quote.get("source_card_id") not in allowed:
                raise LessonValidationError(f"{section_id} evidence quote cites a card outside its source list")
            if quote.get("evidence_type") not in {"transcript", "visual"}:
                raise LessonValidationError(f"{section_id} evidence quote has an invalid evidence type")

        fields = section.get("authoring_fields")
        if not isinstance(fields, dict):
            raise LessonValidationError(f"{section_id} authoring fields are missing")
        explanation = fields.get("concept_explanation")
        if not isinstance(explanation, dict):
            raise LessonValidationError(f"{section_id} concept explanation must include text and citations")
        _text(explanation.get("text"), f"{section_id} concept explanation")
        _citations(explanation.get("source_card_ids"), allowed, f"{section_id} concept explanation")

        objectives = fields.get("learning_objectives")
        if not isinstance(objectives, list) or not objectives:
            raise LessonValidationError(f"{section_id} needs at least one learning objective")
        for objective in objectives:
            if not isinstance(objective, dict):
                raise LessonValidationError(f"{section_id} has a malformed learning objective")
            _text(objective.get("text"), f"{section_id} learning objective")
            _citations(objective.get("source_card_ids"), allowed, f"{section_id} learning objective")

        example = fields.get("worked_example")
        if not isinstance(example, dict):
            raise LessonValidationError(f"{section_id} worked example is required")
        _text(example.get("prompt"), f"{section_id} example prompt")
        _text(example.get("solution"), f"{section_id} example solution")
        _citations(example.get("source_card_ids"), allowed, f"{section_id} worked example")

        questions = fields.get("practice_questions")
        if not isinstance(questions, list) or not questions:
            raise LessonValidationError(f"{section_id} needs practice questions")
        for question in questions:
            if not isinstance(question, dict):
                raise LessonValidationError(f"{section_id} has a malformed practice question")
            _text(question.get("prompt"), f"{section_id} question prompt")
            _text(question.get("expected_answer"), f"{section_id} expected answer")
            _text(question.get("explanation"), f"{section_id} answer explanation")
            _citations(question.get("source_card_ids"), allowed, f"{section_id} practice question")

        answer_key = fields.get("answer_key")
        if not isinstance(answer_key, list) or len(answer_key) != len(questions):
            raise LessonValidationError(f"{section_id} answer key must match practice questions")
        for answer in answer_key:
            if not isinstance(answer, dict):
                raise LessonValidationError(f"{section_id} has a malformed answer-key item")
            _text(answer.get("answer"), f"{section_id} answer key")
            _citations(answer.get("source_card_ids"), allowed, f"{section_id} answer key")

        section_reports.append({
            "section_id": section_id,
            "structural_checks_passed": True,
            "authored_items_checked": 2 + len(objectives) + len(questions) + len(answer_key),
            "source_card_ids": sorted(allowed),
        })

    return {
        "schema_version": 1,
        "artifact_type": "lesson_validation_report",
        "source_id": source_id,
        "status": "structural_checks_passed_pending_human_semantic_review",
        "sections": section_reports,
        "human_semantic_review_required": True,
        "validated": False,
        "training_performed": False,
        "model_weights_modified": False,
    }


def validate_lesson_file(input_path: str | Path, output_path: str | Path) -> dict[str, Any]:
    source, output = Path(input_path), Path(output_path)
    if source.is_symlink() or not source.is_file() or source.stat().st_size > MAX_INPUT_BYTES:
        raise LessonValidationError("lesson input must be a bounded regular file")
    if output.exists() or output.is_symlink():
        raise LessonValidationError("output path already exists or is a symlink")
    try:
        scaffold = json.loads(source.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LessonValidationError("lesson input is not valid UTF-8 JSON") from exc
    report = validate_lesson_authoring_scaffold(scaffold)
    payload = json.dumps(report, ensure_ascii=False, indent=2).encode("utf-8")
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".aria-validation-", dir=output.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload + b"\n")
            stream.flush()
            os.fsync(stream.fileno())
        if output.exists() or output.is_symlink():
            raise LessonValidationError("output path appeared during validation")
        os.link(temporary, output)
    except FileExistsError as exc:
        raise LessonValidationError("output path already exists") from exc
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return report
