"""Build a human-authoring scaffold from reviewed lesson evidence.

No explanations, examples, answers, or learning claims are generated here.
The scaffold only quotes approved evidence and leaves pedagogical content blank.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

MAX_INPUT_BYTES = 20_000_000
MAX_CARDS = 20_000


class LessonAuthoringError(ValueError):
    """Raised when an evidence pack cannot safely become an authoring scaffold."""


def build_lesson_authoring_scaffold(evidence_pack: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(evidence_pack, dict):
        raise LessonAuthoringError("evidence pack must be an object")
    if evidence_pack.get("schema_version") != 1 or evidence_pack.get("artifact_type") != "lesson_evidence_cards":
        raise LessonAuthoringError("unsupported evidence pack")
    if evidence_pack.get("status") != "evidence_pack_pending_authoring":
        raise LessonAuthoringError("evidence pack is not pending authoring")
    if evidence_pack.get("training_performed") is not False or evidence_pack.get("model_weights_modified") is not False:
        raise LessonAuthoringError("evidence pack has an invalid training state")
    source_id = evidence_pack.get("source_id")
    cards = evidence_pack.get("cards")
    if not isinstance(source_id, str) or not source_id.strip():
        raise LessonAuthoringError("source_id is required")
    if not isinstance(cards, list) or not cards or len(cards) > MAX_CARDS:
        raise LessonAuthoringError("cards must be a non-empty bounded list")

    sections = []
    seen_ids = set()
    for index, card in enumerate(cards):
        if not isinstance(card, dict):
            raise LessonAuthoringError(f"card {index} must be an object")
        card_id = card.get("card_id")
        if not isinstance(card_id, str) or not card_id.strip() or card_id in seen_ids:
            raise LessonAuthoringError(f"card {index} has a missing or duplicate card_id")
        seen_ids.add(card_id)
        if card.get("source_id") != source_id:
            raise LessonAuthoringError(f"card {index} has mismatched source identity")
        if card.get("authoring_status") != "pending_human_authoring" or card.get("validated") is not False:
            raise LessonAuthoringError(f"card {index} is not unvalidated evidence")
        start, end = card.get("start_ms"), card.get("end_ms")
        if type(start) is not int or type(end) is not int or start < 0 or end < start:
            raise LessonAuthoringError(f"card {index} has invalid timestamps")
        transcript = card.get("transcript_evidence")
        visuals = card.get("visual_evidence")
        if not isinstance(transcript, str) or not transcript.strip():
            raise LessonAuthoringError(f"card {index} has no transcript evidence")
        if not isinstance(visuals, list) or not all(isinstance(v, str) and v.strip() for v in visuals):
            raise LessonAuthoringError(f"card {index} has invalid visual evidence")
        sections.append({
            "section_id": f"section-{index + 1:05d}",
            "source_card_ids": [card_id],
            "source_interval_ms": {"start": start, "end": end},
            "evidence_quotes": [{"text": transcript, "source_card_id": card_id, "evidence_type": "transcript"}]
                + [{"text": item, "source_card_id": card_id, "evidence_type": "visual"} for item in visuals],
            "authoring_fields": {
                "concept_explanation": None,
                "learning_objectives": [],
                "worked_example": None,
                "practice_questions": [],
                "answer_key": None,
            },
            "authoring_status": "human_authoring_required",
            "validated": False,
        })

    return {
        "schema_version": 1,
        "artifact_type": "lesson_authoring_scaffold",
        "source_id": source_id,
        "sections": sections,
        "status": "pending_human_authoring",
        "validation_status": "not_validated",
        "training_performed": False,
        "model_weights_modified": False,
    }


def export_lesson_authoring_scaffold(evidence_path: str | Path, output_path: str | Path) -> dict[str, Any]:
    source, output = Path(evidence_path), Path(output_path)
    if source.is_symlink() or not source.is_file() or source.stat().st_size > MAX_INPUT_BYTES:
        raise LessonAuthoringError("evidence input must be a bounded regular file")
    if output.exists() or output.is_symlink():
        raise LessonAuthoringError("output path already exists or is a symlink")
    try:
        pack = json.loads(source.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LessonAuthoringError("evidence input is not valid UTF-8 JSON") from exc
    result = build_lesson_authoring_scaffold(pack)
    payload = json.dumps(result, ensure_ascii=False, indent=2).encode("utf-8")
    if len(payload) > MAX_INPUT_BYTES:
        raise LessonAuthoringError("authoring scaffold exceeds the size limit")
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".aria-authoring-", dir=output.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload + b"\\n")
            stream.flush()
            os.fsync(stream.fileno())
        if output.exists() or output.is_symlink():
            raise LessonAuthoringError("output path appeared during export")
        os.link(temporary, output)
    except FileExistsError as exc:
        raise LessonAuthoringError("output path already exists") from exc
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return result
