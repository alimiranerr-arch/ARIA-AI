"""Create provenance-preserving lesson evidence cards from approved alignment.

This is not lesson generation or model training: it packages reviewed source
segments for a later authoring/validation step without inventing explanations.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

MAX_INPUT_BYTES = 20_000_000
MAX_CARDS = 20_000


class LessonEvidenceError(ValueError):
    """Raised when an alignment artifact is not safe to convert."""


def build_lesson_evidence_cards(artifact: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(artifact, dict):
        raise LessonEvidenceError("alignment artifact must be an object")
    if artifact.get("schema_version") != 1 or artifact.get("artifact_type") != "approved_audio_visual_alignment":
        raise LessonEvidenceError("unsupported alignment artifact")
    if artifact.get("status") != "aligned_pending_learning_validation":
        raise LessonEvidenceError("alignment is not awaiting learning validation")
    if artifact.get("training_performed") is not False or artifact.get("model_weights_modified") is not False:
        raise LessonEvidenceError("source artifact contains an invalid training state")
    source_id = artifact.get("source_id")
    if not isinstance(source_id, str) or not source_id.strip():
        raise LessonEvidenceError("source_id is required")
    audits = artifact.get("review_audit")
    if not isinstance(audits, list) or not audits:
        raise LessonEvidenceError("human review audit is required")
    reviewed_hashes = set()
    for audit in audits:
        if not isinstance(audit, dict) or any(
            not isinstance(audit.get(key), str) or not audit[key].strip()
            for key in ("record_sha256", "reviewer", "reviewed_at")
        ):
            raise LessonEvidenceError("review audit entry is incomplete")
        digest = audit["record_sha256"]
        if len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
            raise LessonEvidenceError("review audit contains an invalid SHA-256 digest")
        reviewed_hashes.add(digest)
    segments = artifact.get("segments")
    if not isinstance(segments, list) or not segments or len(segments) > MAX_CARDS:
        raise LessonEvidenceError("segments must be a non-empty bounded list")
    cards = []
    for index, segment in enumerate(segments):
        if not isinstance(segment, dict) or segment.get("source_id") != source_id:
            raise LessonEvidenceError(f"segment {index} has invalid source identity")
        start, end = segment.get("start_ms"), segment.get("end_ms")
        if type(start) is not int or type(end) is not int or start < 0 or end < start:
            raise LessonEvidenceError(f"segment {index} has invalid timestamps")
        transcript = segment.get("transcript")
        visuals = segment.get("visual_descriptions")
        audio_ids, visual_ids = segment.get("audio_record_ids"), segment.get("visual_record_ids")
        if not isinstance(transcript, str) or not transcript.strip():
            raise LessonEvidenceError(f"segment {index} has no transcript evidence")
        if not isinstance(visuals, list) or not all(isinstance(v, str) and v.strip() for v in visuals):
            raise LessonEvidenceError(f"segment {index} has invalid visual evidence")
        if not isinstance(audio_ids, list) or not audio_ids or not all(isinstance(x, str) and x for x in audio_ids):
            raise LessonEvidenceError(f"segment {index} has invalid audio provenance")
        if not isinstance(visual_ids, list) or not all(isinstance(x, str) and x for x in visual_ids):
            raise LessonEvidenceError(f"segment {index} has invalid visual provenance")
        if not set(audio_ids + visual_ids).issubset(reviewed_hashes):
            raise LessonEvidenceError(f"segment {index} references records absent from the review audit")
        if segment.get("alignment_status") not in {"aligned", "audio_only_no_visual_match"}:
            raise LessonEvidenceError(f"segment {index} has invalid alignment status")
        cards.append({
            "card_id": f"{source_id}:{index:05d}",
            "source_id": source_id,
            "start_ms": start,
            "end_ms": end,
            "transcript_evidence": transcript,
            "visual_evidence": list(visuals),
            "audio_record_ids": list(audio_ids),
            "visual_record_ids": list(visual_ids),
            "alignment_status": segment["alignment_status"],
            "authoring_status": "pending_human_authoring",
            "validated": False,
        })
    return {
        "schema_version": 1,
        "artifact_type": "lesson_evidence_cards",
        "source_id": source_id,
        "review_audit": audits,
        "cards": cards,
        "status": "evidence_pack_pending_authoring",
        "training_performed": False,
        "model_weights_modified": False,
    }


def export_lesson_evidence_cards(alignment_path: str | Path, output_path: str | Path) -> dict[str, Any]:
    source, output = Path(alignment_path), Path(output_path)
    if source.is_symlink() or not source.is_file() or source.stat().st_size > MAX_INPUT_BYTES:
        raise LessonEvidenceError("alignment input must be a bounded regular file")
    if output.exists() or output.is_symlink():
        raise LessonEvidenceError("output path already exists or is a symlink")
    try:
        artifact = json.loads(source.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LessonEvidenceError("alignment input is not valid UTF-8 JSON") from exc
    result = build_lesson_evidence_cards(artifact)
    payload = json.dumps(result, ensure_ascii=False, indent=2).encode("utf-8")
    if len(payload) > MAX_INPUT_BYTES:
        raise LessonEvidenceError("evidence pack exceeds the size limit")
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".aria-evidence-", dir=output.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload + b"\\n")
            stream.flush()
            os.fsync(stream.fileno())
        if output.exists() or output.is_symlink():
            raise LessonEvidenceError("output path appeared during export")
        os.link(temporary, output)
    except FileExistsError as exc:
        raise LessonEvidenceError("output path already exists") from exc
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return result
