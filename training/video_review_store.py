"""Safe persistence helpers for human review of video-ingestion reports."""
from __future__ import annotations

import json
from hashlib import sha256
import os
import tempfile
from dataclasses import fields
from pathlib import Path
from typing import Any

from aria.learning_records import LearningRecord
from training.learning_review import review_learning_record

MAX_REPORT_BYTES = 20_000_000
MAX_REPORT_RECORDS = 10_000


class VideoReviewStoreError(ValueError):
    """Raised when a video review report is malformed or unsafe."""


def _record_from_dict(value: Any) -> LearningRecord:
    if not isinstance(value, dict):
        raise VideoReviewStoreError("record must be an object")
    allowed = {field.name for field in fields(LearningRecord)}
    if set(value) != allowed:
        raise VideoReviewStoreError("record fields do not match the learning-record schema")
    data = dict(value)
    provenance = data.get("processing_provenance")
    if not isinstance(provenance, (list, tuple)):
        raise VideoReviewStoreError("record provenance must be a list")
    data["processing_provenance"] = tuple(provenance)
    try:
        record = LearningRecord(**data)
    except (TypeError, ValueError) as exc:
        raise VideoReviewStoreError("learning record is malformed") from exc
    if not isinstance(record.content, str) or not record.content.strip():
        raise VideoReviewStoreError("record content is invalid")
    if (not isinstance(record.content_sha256, str)
        or record.content_sha256 != sha256(record.content.strip().encode("utf-8")).hexdigest()):
        raise VideoReviewStoreError("record content hash does not match its content")
    return record


def load_video_review_report(path: str | Path) -> dict[str, Any]:
    report_path = Path(path)
    if report_path.is_symlink() or not report_path.is_file():
        raise VideoReviewStoreError("report must be a regular, non-symlink file")
    try:
        raw = report_path.read_bytes()
        if len(raw) > MAX_REPORT_BYTES:
            raise VideoReviewStoreError("report exceeds the size limit")
        report = json.loads(raw.decode("utf-8"))
    except VideoReviewStoreError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise VideoReviewStoreError("report cannot be read as valid JSON") from exc
    if (not isinstance(report, dict)
        or type(report.get("schema_version")) is not int
        or report.get("schema_version") != 1
        or not isinstance(report.get("records"), list)
        or len(report["records"]) > MAX_REPORT_RECORDS
        or report.get("training_performed") is not False):
        raise VideoReviewStoreError("report schema or training state is invalid")
    for item in report["records"]:
        _record_from_dict(item.get("record", item) if isinstance(item, dict) else item)
    return report


def review_video_report_record(
    path: str | Path,
    index: int,
    *,
    reviewer: str,
    decision: str,
    rationale: str,
    rights_verified: bool,
    content_verified: bool,
) -> dict[str, Any]:
    """Review one pending record and atomically persist its decision and audit."""
    report_path = Path(path)
    report = load_video_review_report(report_path)
    if type(index) is not int or not 0 <= index < len(report["records"]):
        raise VideoReviewStoreError("record index is outside the report")
    item = report["records"][index]
    existing_audit = item.get("review_audit") if isinstance(item, dict) else None
    if existing_audit is not None:
        raise VideoReviewStoreError("record already has a review audit")
    record_data = item.get("record", item)
    record = _record_from_dict(record_data)
    try:
        result = review_learning_record(
            record,
            reviewer=reviewer,
            decision=decision,
            rationale=rationale,
            rights_verified=rights_verified,
            content_verified=content_verified,
        )
    except ValueError as exc:
        raise VideoReviewStoreError(str(exc)) from exc

    report["records"][index] = {
        "record": result.record.to_dict(),
        "review_audit": {
            "reviewer": result.reviewer,
            "reviewed_at": result.reviewed_at,
            "rationale": result.rationale,
            "rights_verified": result.rights_verified,
            "content_verified": result.content_verified,
        },
    }
    decisions = [
        entry.get("record", entry).get("decision")
        for entry in report["records"]
    ]
    report["status"] = (
        "human_review_complete"
        if all(decision in {"approved", "rejected"} for decision in decisions)
        else "pending_human_review"
    )
    # This is review only. No training job is started by this store.
    report["training_performed"] = False
    payload = json.dumps(report, ensure_ascii=False, indent=2).encode("utf-8")
    if len(payload) > MAX_REPORT_BYTES:
        raise VideoReviewStoreError("updated report exceeds the size limit")
    fd, temporary = tempfile.mkstemp(prefix=".aria-video-review-", dir=report_path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.write(b"\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, report_path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return report
