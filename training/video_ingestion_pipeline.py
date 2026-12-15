"""Orchestrate authorized local video learning into review-first records.

The pipeline coordinates pluggable speech and vision providers, but supplies no
provider implementation. It never downloads media or approves training data.
All generated records remain pending until provenance and rights are reviewed.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Protocol, Any

from aria.learning_records import LearningRecord, create_learning_record
from training.audio_transcript_adapter import audio_segments_to_learning_records
from training.video_frame_extract import VideoFrame, extract_video_frames


class SpeechToTextProvider(Protocol):
    name: str
    version: str

    def transcribe(self, video_path: Path, *, language: str) -> Sequence[Mapping[str, Any]]:
        """Return timestamped segments with text, start_ms and end_ms."""


class FrameUnderstandingProvider(Protocol):
    name: str
    version: str

    def describe_frame(self, frame_path: Path, *, timestamp_ms: int) -> str:
        """Describe only visible frame content; do not infer unseen audio."""


def process_authorized_local_video(
    video_path: str | Path,
    *,
    source_id: str,
    title: str,
    source_url: str,
    license_name: str,
    license_url: str | None,
    language: str,
    speech_provider: SpeechToTextProvider,
    vision_provider: FrameUnderstandingProvider,
    frame_output_dir: str | Path,
    duration_seconds: float,
    interval_seconds: float = 5.0,
    max_frames: int = 12,
) -> tuple[list[LearningRecord], list[VideoFrame]]:
    """Create pending transcript and frame-description records for review.

    Provider calls are explicit and injectable. The function does not claim
    model training, does not persist raw video, and fails closed if either
    provider returns malformed or empty output.
    """
    source = Path(video_path)
    if source.is_symlink() or not source.is_file():
        raise ValueError("video_path must be a regular, non-symlink local file")
    for field, value in (
        ("source_id", source_id), ("title", title), ("source_url", source_url),
        ("license_name", license_name), ("language", language),
    ):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field} is required")
    if not source_url.startswith("https://"):
        raise ValueError("source_url must use HTTPS")
    for provider, fields in (
        (speech_provider, ("name", "version")),
        (vision_provider, ("name", "version")),
    ):
        if any(not isinstance(getattr(provider, field, None), str)
               or not getattr(provider, field).strip() for field in fields):
            raise ValueError("providers must expose non-empty name and version")

    # Speech recognition is performed only by the explicitly supplied provider.
    segments = speech_provider.transcribe(source, language=language)
    audio_records = audio_segments_to_learning_records(
        segments,
        source_id=source_id,
        title=title,
        source_url=source_url,
        license_name=license_name,
        license_url=license_url,
        language=language,
        engine_name=speech_provider.name,
        engine_version=speech_provider.version,
    )

    frames = extract_video_frames(
        source,
        frame_output_dir,
        duration_seconds=duration_seconds,
        interval_seconds=interval_seconds,
        max_frames=max_frames,
    )
    if not frames:
        raise ValueError("video frame extraction returned no frames")

    visual_records: list[LearningRecord] = []
    for frame in frames:
        description = vision_provider.describe_frame(
            Path(frame.path), timestamp_ms=frame.timestamp_ms
        )
        if not isinstance(description, str) or not description.strip():
            raise ValueError("vision provider returned an empty frame description")
        visual_records.append(create_learning_record(
            source_type="video",
            source_id=source_id,
            title=title,
            content=description,
            source_url=source_url,
            license_name=license_name,
            license_url=license_url,
            language=language,
            start_ms=frame.timestamp_ms,
            end_ms=frame.timestamp_ms,
            processing_provenance=[
                f"frame_extractor:ffmpeg",
                f"vision:{vision_provider.name}:{vision_provider.version}",
                f"frame_sha256:{frame.sha256}",
            ],
        ))

    # Preserve pending status from create_learning_record; never auto-approve.
    return audio_records + visual_records, frames
