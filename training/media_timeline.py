"""Deterministic timestamp alignment for locally extracted video frames and transcripts.

This module aligns existing metadata only. It does not interpret images, infer meaning,
or claim that a lesson has been understood.
"""
from __future__ import annotations

import math
from typing import Any, Iterable


class TimelineInputError(ValueError):
    """Raised when media timestamps or records are malformed."""


def _timestamp(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TimelineInputError(f"{field} must be a number")
    result = float(value)
    if not math.isfinite(result) or result < 0:
        raise TimelineInputError(f"{field} must be finite and non-negative")
    return result


def align_media_timeline(
    transcript_segments: Iterable[dict[str, Any]],
    frame_records: Iterable[dict[str, Any]],
    *,
    context_window_seconds: float = 2.0,
) -> dict[str, Any]:
    """Return a stable chronological timeline and per-segment frame associations.

    Transcript records require start, end, and text. Frame records require
    timestamp_seconds and path. Frames inside a speech interval are associated
    directly; when none overlap, the nearest frame is attached as context only
    if it falls within context_window_seconds.
    """
    window = _timestamp(context_window_seconds, "context_window_seconds")
    segments = []
    for index, item in enumerate(transcript_segments):
        if not isinstance(item, dict):
            raise TimelineInputError(f"transcript segment {index} must be an object")
        start = _timestamp(item.get("start"), f"transcript[{index}].start")
        end = _timestamp(item.get("end"), f"transcript[{index}].end")
        if end < start:
            raise TimelineInputError(f"transcript segment {index} ends before it starts")
        text = item.get("text")
        if not isinstance(text, str) or not text.strip():
            raise TimelineInputError(f"transcript segment {index}.text must be non-empty")
        segments.append({"index": index, "start": start, "end": end, "text": text})

    frames = []
    for index, item in enumerate(frame_records):
        if not isinstance(item, dict):
            raise TimelineInputError(f"frame record {index} must be an object")
        timestamp = _timestamp(item.get("timestamp_seconds"), f"frame[{index}].timestamp_seconds")
        path = item.get("path")
        if not isinstance(path, str) or not path.strip():
            raise TimelineInputError(f"frame record {index}.path must be non-empty")
        frames.append({"index": index, "timestamp_seconds": timestamp, "path": path})

    frames.sort(key=lambda frame: (frame["timestamp_seconds"], frame["index"]))
    associations = []
    used_frame_indexes = set()
    for segment in segments:
        matched = [
            frame for frame in frames
            if segment["start"] <= frame["timestamp_seconds"] <= segment["end"]
        ]
        association = "overlap"
        if not matched and frames:
            nearest = min(
                frames,
                key=lambda frame: (
                    min(abs(frame["timestamp_seconds"] - segment["start"]),
                        abs(frame["timestamp_seconds"] - segment["end"])),
                    frame["timestamp_seconds"],
                    frame["index"],
                ),
            )
            distance = min(
                abs(nearest["timestamp_seconds"] - segment["start"]),
                abs(nearest["timestamp_seconds"] - segment["end"]),
            )
            if distance <= window:
                matched = [nearest]
                association = "nearest_context"
        for frame in matched:
            used_frame_indexes.add(frame["index"])
        associations.append({
            "transcript_index": segment["index"],
            "start": segment["start"],
            "end": segment["end"],
            "text": segment["text"],
            "frames": [
                {"timestamp_seconds": frame["timestamp_seconds"], "path": frame["path"]}
                for frame in matched
            ],
            "frame_association": association if matched else "none",
        })

    events = [
        {"timestamp_seconds": segment["start"], "event_type": "speech",
         "source_index": segment["index"], "text": segment["text"]}
        for segment in segments
    ]
    events.extend(
        {"timestamp_seconds": frame["timestamp_seconds"], "event_type": "frame",
         "source_index": frame["index"], "path": frame["path"]}
        for frame in frames
    )
    events.sort(key=lambda event: (
        event["timestamp_seconds"],
        0 if event["event_type"] == "frame" else 1,
        event["source_index"],
    ))
    return {
        "schema_version": 1,
        "alignment_method": "timestamp_overlap_with_bounded_nearest_context",
        "context_window_seconds": window,
        "segments": associations,
        "events": events,
        "unmatched_frames": [
            {"timestamp_seconds": frame["timestamp_seconds"], "path": frame["path"]}
            for frame in frames if frame["index"] not in used_frame_indexes
        ],
        "interpretation_status": "not_performed",
        "training_status": "not_approved",
    }
