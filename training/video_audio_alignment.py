"""Timestamp-based alignment of authorized audio and visual learning records.

This module does not infer image contents or transcribe audio. It joins
independently reviewed/extracted descriptions only when their timestamps
overlap (with a bounded tolerance), preserving unmatched segments explicitly.
"""
from __future__ import annotations

from dataclasses import dataclass

from aria.learning_records import LearningRecord


@dataclass(frozen=True)
class AlignedLearningSegment:
    source_id: str
    start_ms: int
    end_ms: int
    transcript: str | None
    visual_descriptions: tuple[str, ...]
    audio_record_ids: tuple[str, ...]
    visual_record_ids: tuple[str, ...]
    alignment_status: str


def _validate_record(record: LearningRecord, expected_type: str) -> None:
    if not isinstance(record, LearningRecord):
        raise ValueError("alignment inputs must be LearningRecord instances")
    if record.source_type != expected_type:
        raise ValueError(f"expected {expected_type} records")
    if record.start_ms is None or record.end_ms is None:
        raise ValueError("every alignment record needs start and end timestamps")
    if record.end_ms < record.start_ms:
        raise ValueError("record timestamps are reversed")
    if record.decision != "approved" or not record.upstream_sources_reviewed:
        raise ValueError("alignment requires records with reviewed provenance")


def align_audio_visual_records(
    audio_records: list[LearningRecord],
    visual_records: list[LearningRecord],
    *,
    tolerance_ms: int = 750,
) -> list[AlignedLearningSegment]:
    """Join reviewed audio transcript and visual descriptions by time overlap."""
    if type(tolerance_ms) is not int or not 0 <= tolerance_ms <= 5_000:
        raise ValueError("tolerance_ms must be between 0 and 5000")
    if not isinstance(audio_records, list) or not isinstance(visual_records, list):
        raise ValueError("audio_records and visual_records must be lists")
    if not audio_records:
        raise ValueError("at least one audio record is required")

    for record in audio_records:
        _validate_record(record, "audio")
    for record in visual_records:
        _validate_record(record, "video")

    source_ids = {record.source_id for record in audio_records}
    if len(source_ids) != 1 or any(record.source_id not in source_ids for record in visual_records):
        raise ValueError("audio and visual records must share exactly one source_id")

    aligned: list[AlignedLearningSegment] = []
    for audio in sorted(audio_records, key=lambda item: (item.start_ms, item.end_ms)):
        matches = [
            visual for visual in visual_records
            if visual.start_ms <= audio.end_ms + tolerance_ms
            and visual.end_ms + tolerance_ms >= audio.start_ms
        ]
        matches.sort(key=lambda item: (item.start_ms, item.end_ms))
        aligned.append(AlignedLearningSegment(
            source_id=audio.source_id,
            start_ms=audio.start_ms,
            end_ms=audio.end_ms,
            transcript=audio.content,
            visual_descriptions=tuple(item.content for item in matches),
            audio_record_ids=(audio.content_sha256,),
            visual_record_ids=tuple(item.content_sha256 for item in matches),
            alignment_status="aligned" if matches else "audio_only_no_visual_match",
        ))

    return aligned
