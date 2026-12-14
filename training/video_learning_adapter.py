"""Convert authorized local video captions into common review-first records.

No media is downloaded or decoded here. The caller supplies caption text that
they are permitted to process. Timestamp ranges remain attached to each chunk.
"""
from __future__ import annotations

from aria.learning_records import LearningRecord, create_learning_record
from training.video_transcript_ingest import parse_captions

_MAX_CAPTION_CHARS = 2_000_000


def ingest_video_captions(
    caption_text: str,
    *,
    source_id: str,
    title: str,
    source_url: str,
    license_name: str,
    license_url: str | None = None,
    language: str,
    max_chars: int = 1200,
) -> list[LearningRecord]:
    """Create pending timestamped records from user-provided SRT/VTT text."""
    if not isinstance(caption_text, str) or not caption_text.strip():
        raise ValueError("caption_text must be a non-empty string")
    if len(caption_text) > _MAX_CAPTION_CHARS:
        raise ValueError("caption file exceeds the permitted character limit")
    if max_chars < 100 or max_chars > 20_000:
        raise ValueError("max_chars must be between 100 and 20000")

    cues = parse_captions(caption_text)
    if not cues:
        raise ValueError("No timestamped captions found")

    records: list[LearningRecord] = []
    chunk: list[dict] = []
    chunk_chars = 0
    chunk_start = None
    chunk_end = None

    def flush() -> None:
        nonlocal chunk, chunk_chars, chunk_start, chunk_end
        if not chunk:
            return
        content = " ".join(item["text"] for item in chunk)
        records.append(create_learning_record(
            source_type="video",
            source_id=source_id,
            title=title,
            content=content,
            source_url=source_url,
            license_name=license_name,
            license_url=license_url,
            language=language,
            start_ms=chunk_start,
            end_ms=chunk_end,
        ))
        chunk, chunk_chars, chunk_start, chunk_end = [], 0, None, None

    for cue in cues:
        cue_size = len(cue["text"]) + 1
        if chunk and chunk_chars + cue_size > max_chars:
            flush()
        if chunk_start is None:
            chunk_start = cue["start_ms"]
        chunk_end = cue["end_ms"]
        chunk.append(cue)
        chunk_chars += cue_size
    flush()
    return records
