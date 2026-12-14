"""Normalize externally generated timestamped audio transcripts.

This module does not perform speech recognition. It accepts transcript segments
from a separately selected speech-to-text engine and keeps them pending review.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from aria.learning_records import LearningRecord, create_learning_record

_MAX_TOTAL_CHARS = 2_000_000
_MAX_SEGMENTS = 10_000
_MAX_SEGMENT_CHARS = 20_000


def audio_segments_to_learning_records(
    segments: Iterable[Mapping[str, Any]],
    *,
    source_id: str,
    title: str,
    source_url: str | None = None,
    license_name: str,
    license_url: str | None = None,
    language: str,
    engine_name: str,
    engine_version: str,
) -> list[LearningRecord]:
    """Convert STT output segments into pending, timestamped audio records."""
    if not isinstance(engine_name, str) or not engine_name.strip():
        raise ValueError("engine_name must be a non-empty string")
    if not isinstance(engine_version, str) or not engine_version.strip():
        raise ValueError("engine_version must be a non-empty string")

    records: list[LearningRecord] = []
    total_chars = 0
    previous_start = -1
    for index, segment in enumerate(segments):
        if index >= _MAX_SEGMENTS:
            raise ValueError("audio transcript contains too many segments")
        if not isinstance(segment, Mapping):
            raise ValueError("each audio segment must be a mapping")
        text = segment.get("text")
        start_ms = segment.get("start_ms")
        end_ms = segment.get("end_ms")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("audio segment text must be non-empty")
        if len(text) > _MAX_SEGMENT_CHARS:
            raise ValueError("audio segment exceeds the character limit")
        if type(start_ms) is not int or type(end_ms) is not int:
            raise ValueError("audio segment timestamps must be integer milliseconds")
        if start_ms < 0 or end_ms < start_ms or start_ms < previous_start:
            raise ValueError("audio segment timestamps are invalid or out of order")
        total_chars += len(text)
        if total_chars > _MAX_TOTAL_CHARS:
            raise ValueError("audio transcript exceeds the total character limit")

        records.append(create_learning_record(
            source_type="audio",
            source_id=source_id,
            title=title,
            content=text.strip(),
            source_url=source_url,
            license_name=license_name,
            license_url=license_url,
            language=language,
            start_ms=start_ms,
            end_ms=end_ms,
            upstream_sources_reviewed=[f"speech_to_text:{engine_name}:{engine_version}"],
        ))
        previous_start = start_ms

    if not records:
        raise ValueError("audio transcript contains no segments")
    return records
