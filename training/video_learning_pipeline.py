"""End-to-end orchestration for the current local video-learning stages.

This wires together media extraction, optional local transcription, timestamp
alignment, and the explicit lesson-analyzer contract. It does not bundle a
vision-language model: without a configured adapter, analysis remains
not_configured. Adapter implementations must load frame references themselves
and preserve evidence IDs in their claims.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from training.media_timeline import align_media_timeline
from training.multimodal_lesson_analyzer import analyze_lesson


class VideoPipelineError(ValueError):
    """Raised when stage outputs cannot be safely joined."""


def _frame_records(media_assets: dict[str, Any]) -> list[dict[str, Any]]:
    frames = media_assets.get("frames")
    if not isinstance(frames, list) or any(not isinstance(p, str) or not p for p in frames):
        raise VideoPipelineError("media_assets.frames must be a list of frame paths")
    if len(frames) > 120:
        raise VideoPipelineError("frame count exceeds the 120-frame pipeline limit")

    sampling_mode = media_assets.get("sampling_mode", "uniform")
    if sampling_mode == "scene":
        timestamps = media_assets.get("frame_timestamps_seconds")
        if not isinstance(timestamps, list) or len(timestamps) != len(frames):
            raise VideoPipelineError(
                "scene sampling requires one timestamp for every extracted frame"
            )
    elif sampling_mode == "uniform":
        interval = media_assets.get("frame_interval_seconds", 10)
        if isinstance(interval, bool) or not isinstance(interval, int) or interval < 1:
            raise VideoPipelineError("uniform frame interval must be a positive integer")
        timestamps = [index * interval for index in range(len(frames))]
    else:
        raise VideoPipelineError("unsupported frame sampling mode")

    records = []
    for path, timestamp in zip(frames, timestamps):
        if isinstance(timestamp, bool) or not isinstance(timestamp, (int, float)):
            raise VideoPipelineError("frame timestamp must be numeric")
        records.append({"timestamp_seconds": float(timestamp), "path": str(Path(path))})
    return records


def _transcript_segments(transcription: dict[str, Any] | None) -> list[dict[str, Any]]:
    if transcription is None:
        return []
    if not isinstance(transcription, dict):
        raise VideoPipelineError("transcription must be an object")
    raw_segments = transcription.get("segments")
    if not isinstance(raw_segments, list):
        raise VideoPipelineError("transcription.segments must be a list")
    segments = []
    for index, segment in enumerate(raw_segments):
        if not isinstance(segment, dict):
            raise VideoPipelineError(f"transcript segment {index} must be an object")
        start_ms, end_ms, text = (
            segment.get("start_ms"), segment.get("end_ms"), segment.get("text")
        )
        if (
            isinstance(start_ms, bool) or not isinstance(start_ms, (int, float))
            or isinstance(end_ms, bool) or not isinstance(end_ms, (int, float))
            or start_ms < 0 or end_ms < start_ms
            or not isinstance(text, str) or not text.strip()
        ):
            raise VideoPipelineError(f"transcript segment {index} is invalid")
        segments.append({
            "start": float(start_ms) / 1000,
            "end": float(end_ms) / 1000,
            "text": text.strip(),
        })
    return segments


def analyze_video_assets(
    media_assets: dict[str, Any],
    *,
    source_sha256: str,
    transcription: dict[str, Any] | None = None,
    analyzer: Any | None = None,
    context_window_seconds: float = 2.0,
) -> dict[str, Any]:
    """Join extracted frames and transcript, then request evidence-grounded analysis.

    The optional analyzer implements LessonAnalyzer. Its analyze method receives
    evidence records; frame records contain local file paths. The adapter must
    load image pixels with its configured model/runtime. This orchestrator does
    not interpret image content itself.
    """
    if not isinstance(media_assets, dict):
        raise VideoPipelineError("media_assets must be an object")
    recorded_hash = media_assets.get("source_sha256")
    if not isinstance(source_sha256, str) or not source_sha256:
        raise VideoPipelineError("source_sha256 is required")
    if recorded_hash != source_sha256:
        raise VideoPipelineError("source hash does not match extracted media provenance")
    if transcription is not None:
        if not isinstance(transcription, dict):
            raise VideoPipelineError("transcription must be an object")
        if transcription.get("approved_for_training") is not False:
            raise VideoPipelineError("transcription must remain unapproved for training")

    timeline = align_media_timeline(
        _transcript_segments(transcription),
        _frame_records(media_assets),
        context_window_seconds=context_window_seconds,
    )
    analysis = analyze_lesson(timeline, analyzer)
    return {
        "source_sha256": source_sha256,
        "timeline": timeline,
        "analysis": analysis,
        "pipeline_status": analysis["status"],
        "training_approval": "not_approved",
        "review_status": "pending",
    }
