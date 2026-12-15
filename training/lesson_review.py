"""Auditable human review gate for authored ARIA lesson drafts.

Approval records a human decision; it does not train a model or prove
anything beyond the reviewer's explicitly recorded checks.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MAX_INPUT_BYTES = 20_000_000


class LessonReviewError(ValueError):
    """Raised when a lesson review cannot safely be recorded."""


def _canonical_digest(value: dict[str, Any]) -> str:
    canonical = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def review_lesson(
    scaffold: dict[str, Any],
    validation_report: dict[str, Any],
    *,
    reviewer: str,
    decision: str,
    rationale: str,
    content_verified: bool,
    citations_verified: bool,
) -> dict[str, Any]:
    if not isinstance(scaffold, dict) or not isinstance(validation_report, dict):
        raise LessonReviewError("lesson and validation report must be objects")
    if scaffold.get("schema_version") != 1 or scaffold.get("artifact_type") != "lesson_authoring_scaffold":
        raise LessonReviewError("unsupported lesson scaffold")
    if scaffold.get("status") != "pending_human_authoring":
        raise LessonReviewError("lesson is not awaiting human review")
    if scaffold.get("training_performed") is not False or scaffold.get("model_weights_modified") is not False:
        raise LessonReviewError("lesson has an invalid training state")
    if validation_report.get("schema_version") != 1 or validation_report.get("artifact_type") != "lesson_validation_report":
        raise LessonReviewError("unsupported validation report")
    if validation_report.get("status") != "structural_checks_passed_pending_human_semantic_review":
        raise LessonReviewError("structural validation has not passed")
    if validation_report.get("human_semantic_review_required") is not True or validation_report.get("validated") is not False:
        raise LessonReviewError("validation report has an invalid review state")
    if validation_report.get("training_performed") is not False or validation_report.get("model_weights_modified") is not False:
        raise LessonReviewError("validation report has an invalid training state")
    source_id = scaffold.get("source_id")
    if not isinstance(source_id, str) or not source_id.strip() or validation_report.get("source_id") != source_id:
        raise LessonReviewError("lesson and validation report source IDs do not match")
    sections = scaffold.get("sections")
    report_sections = validation_report.get("sections")
    if not isinstance(sections, list) or not sections or not isinstance(report_sections, list):
        raise LessonReviewError("lesson or validation report has no sections")
    expected = {section.get("section_id") for section in sections if isinstance(section, dict)}
    reported = {
        section.get("section_id")
        for section in report_sections
        if isinstance(section, dict) and section.get("structural_checks_passed") is True
    }
    if len(expected) != len(sections) or expected != reported or len(reported) != len(report_sections):
        raise LessonReviewError("validation report does not cover exactly the lesson sections")
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise LessonReviewError("reviewer is required")
    if not isinstance(rationale, str) or not rationale.strip():
        raise LessonReviewError("review rationale is required")
    if decision not in {"approved", "rejected"}:
        raise LessonReviewError("decision must be approved or rejected")
    if type(content_verified) is not bool or type(citations_verified) is not bool:
        raise LessonReviewError("review checks must be explicit booleans")
    if decision == "approved" and not (content_verified and citations_verified):
        raise LessonReviewError("approval requires content and citation verification")

    return {
        "schema_version": 1,
        "artifact_type": "lesson_human_review",
        "source_id": source_id,
        "lesson_sha256": _canonical_digest(scaffold),
        "validation_report_sha256": _canonical_digest(validation_report),
        "decision": decision,
        "status": "human_review_approved" if decision == "approved" else "human_review_rejected",
        "review_audit": {
            "reviewer": reviewer.strip(),
            "reviewed_at": datetime.now(timezone.utc).isoformat(),
            "rationale": rationale.strip(),
            "content_verified": content_verified,
            "citations_verified": citations_verified,
        },
        "human_review_complete": True,
        "approved_for_learning": decision == "approved",
        "training_performed": False,
        "model_weights_modified": False,
    }


def review_lesson_files(
    lesson_path: str | Path,
    validation_path: str | Path,
    output_path: str | Path,
    **review_args: Any,
) -> dict[str, Any]:
    lesson_file, validation_file, output = Path(lesson_path), Path(validation_path), Path(output_path)
    for source in (lesson_file, validation_file):
        if source.is_symlink() or not source.is_file() or source.stat().st_size > MAX_INPUT_BYTES:
            raise LessonReviewError("review inputs must be bounded regular non-symlink files")
    if output.exists() or output.is_symlink():
        raise LessonReviewError("review output already exists or is a symlink")
    try:
        lesson = json.loads(lesson_file.read_text(encoding="utf-8"))
        validation = json.loads(validation_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise LessonReviewError("review input is not valid UTF-8 JSON") from exc
    result = review_lesson(lesson, validation, **review_args)
    payload = json.dumps(result, ensure_ascii=False, indent=2).encode("utf-8")
    if len(payload) > MAX_INPUT_BYTES:
        raise LessonReviewError("review artifact exceeds the size limit")
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".aria-lesson-review-", dir=output.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload + b"\n")
            stream.flush()
            os.fsync(stream.fileno())
        if output.exists() or output.is_symlink():
            raise LessonReviewError("review output appeared during review")
        os.link(temporary, output)
    except FileExistsError as exc:
        raise LessonReviewError("review output already exists") from exc
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return result
