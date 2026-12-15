"""Export approved review records as a timestamp-aligned learning artifact.

This is a preparation/export step only. It never starts training or changes
model weights, and it rejects records without complete human review evidence.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from aria.learning_records import LearningRecord
from training.video_audio_alignment import align_audio_visual_records
from training.video_review_store import (
    VideoReviewStoreError,
    _record_from_dict,
    load_video_review_report,
)

MAX_ALIGNMENT_BYTES = 20_000_000


class ApprovedAlignmentError(ValueError):
    """Raised when a review report cannot safely be aligned."""


def build_approved_alignment(report_path: str | Path, *, tolerance_ms: int = 750) -> dict[str, Any]:
    report = load_video_review_report(report_path)
    if report.get("status") != "human_review_complete":
        raise ApprovedAlignmentError("the full report has not completed human review")
    audio: list[LearningRecord] = []
    visual: list[LearningRecord] = []
    audits: list[dict[str, Any]] = []
    for index, item in enumerate(report["records"]):
        data = item.get("record", item) if isinstance(item, dict) else item
        record = _record_from_dict(data)
        if record.decision not in {"approved", "rejected"}:
            raise ApprovedAlignmentError(f"record {index} has not been reviewed")
        if record.approved_for_training != (record.decision == "approved"):
            raise ApprovedAlignmentError(f"record {index} has inconsistent approval state")
        if not record.upstream_sources_reviewed:
            raise ApprovedAlignmentError(f"record {index} lacks reviewed provenance")
        audit = item.get("review_audit") if isinstance(item, dict) else None
        if not isinstance(audit, dict):
            raise ApprovedAlignmentError(f"record {index} has no human review audit")
        if not isinstance(audit.get("reviewer"), str) or not audit["reviewer"].strip():
            raise ApprovedAlignmentError(f"record {index} has no reviewer identity")
        if not isinstance(audit.get("rationale"), str) or not audit["rationale"].strip():
            raise ApprovedAlignmentError(f"record {index} has no review rationale")
        if not isinstance(audit.get("reviewed_at"), str) or not audit["reviewed_at"].strip():
            raise ApprovedAlignmentError(f"record {index} has no review timestamp")
        if type(audit.get("rights_verified")) is not bool or type(audit.get("content_verified")) is not bool:
            raise ApprovedAlignmentError(f"record {index} has invalid review check values")
        if record.decision == "rejected":
            continue
        if audit.get("rights_verified") is not True or audit.get("content_verified") is not True:
            raise ApprovedAlignmentError(f"record {index} lacks complete review checks")
        audits.append({
            "record_sha256": record.content_sha256,
            "reviewer": audit["reviewer"],
            "reviewed_at": audit.get("reviewed_at"),
        })
        if record.source_type == "audio":
            audio.append(record)
        elif record.source_type == "video":
            visual.append(record)
        else:
            raise ApprovedAlignmentError(f"record {index} is not an audio/video record")

    if not audio:
        raise ApprovedAlignmentError("at least one approved audio transcript is required")
    try:
        segments = align_audio_visual_records(audio, visual, tolerance_ms=tolerance_ms)
    except ValueError as exc:
        raise ApprovedAlignmentError(str(exc)) from exc

    return {
        "schema_version": 1,
        "artifact_type": "approved_audio_visual_alignment",
        "source_id": audio[0].source_id,
        "tolerance_ms": tolerance_ms,
        "review_audit": audits,
        "segments": [
            {
                "source_id": segment.source_id,
                "start_ms": segment.start_ms,
                "end_ms": segment.end_ms,
                "transcript": segment.transcript,
                "visual_descriptions": list(segment.visual_descriptions),
                "audio_record_ids": list(segment.audio_record_ids),
                "visual_record_ids": list(segment.visual_record_ids),
                "alignment_status": segment.alignment_status,
            }
            for segment in segments
        ],
        "status": "aligned_pending_learning_validation",
        "training_performed": False,
        "model_weights_modified": False,
    }


def export_approved_alignment(
    report_path: str | Path,
    output_path: str | Path,
    *,
    tolerance_ms: int = 750,
) -> dict[str, Any]:
    output = Path(output_path)
    if output.exists() or output.is_symlink():
        raise ApprovedAlignmentError("output path already exists or is a symlink")
    artifact = build_approved_alignment(report_path, tolerance_ms=tolerance_ms)
    payload = json.dumps(artifact, ensure_ascii=False, indent=2).encode("utf-8")
    if len(payload) > MAX_ALIGNMENT_BYTES:
        raise ApprovedAlignmentError("alignment artifact exceeds the size limit")
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".aria-alignment-", dir=output.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.write(b"\n")
            stream.flush()
            os.fsync(stream.fileno())
        if output.exists() or output.is_symlink():
            raise ApprovedAlignmentError("output path appeared during export")
        os.link(temporary, output)
    except FileExistsError as exc:
        raise ApprovedAlignmentError("output path already exists") from exc
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return artifact
