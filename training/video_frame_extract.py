"""Bounded timestamped frame sampling from authorized local video files.

Requires ffmpeg on PATH. No network access, shell command, or model inference is
used. Callers must have permission to process the source video.
"""
from __future__ import annotations

import hashlib
import math
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

_ALLOWED_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
_MAX_INPUT_BYTES = 500_000_000
_MAX_DURATION_SECONDS = 600
_MAX_FRAMES = 24
_MAX_FRAME_BYTES = 8_000_000


@dataclass(frozen=True)
class VideoFrame:
    timestamp_ms: int
    path: str
    size_bytes: int
    sha256: str


def extract_video_frames(
    video_path: str | Path,
    output_dir: str | Path,
    *,
    duration_seconds: float,
    interval_seconds: float = 5.0,
    max_frames: int = 12,
    ffmpeg_binary: str = "ffmpeg",
    timeout_seconds: int = 30,
) -> list[VideoFrame]:
    """Extract a bounded set of timestamped JPEG frames from a local video."""
    source = Path(video_path)
    if source.is_symlink() or not source.is_file():
        raise ValueError("video_path must be a regular, non-symlink file")
    if source.suffix.lower() not in _ALLOWED_SUFFIXES:
        raise ValueError("unsupported video file extension")
    if source.stat().st_size <= 0 or source.stat().st_size > _MAX_INPUT_BYTES:
        raise ValueError("video file size is outside the permitted limit")
    if isinstance(duration_seconds, bool) or not isinstance(duration_seconds, (int, float)) or not math.isfinite(duration_seconds) or not 0 < duration_seconds <= _MAX_DURATION_SECONDS:
        raise ValueError("duration_seconds must be between 0 and 600")
    if isinstance(interval_seconds, bool) or not isinstance(interval_seconds, (int, float)) or not math.isfinite(interval_seconds) or interval_seconds <= 0:
        raise ValueError("interval_seconds must be positive")
    if type(max_frames) is not int or not 1 <= max_frames <= _MAX_FRAMES:
        raise ValueError("max_frames must be between 1 and 24")
    if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 120:
        raise ValueError("timeout_seconds must be between 1 and 120")

    ffmpeg = shutil.which(ffmpeg_binary)
    if ffmpeg is None:
        raise RuntimeError("ffmpeg was not found; install it and ensure it is on PATH")

    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    if destination.is_symlink() or not destination.is_dir():
        raise ValueError("output_dir must be a regular directory, not a symlink")
    destination = destination.resolve()

    timestamps = []
    current = 0.0
    while current < duration_seconds and len(timestamps) < max_frames:
        timestamps.append(round(current * 1000))
        current += interval_seconds

    frames: list[VideoFrame] = []
    with tempfile.TemporaryDirectory(prefix="aria-video-") as temporary:
        temp_dir = Path(temporary)
        for index, timestamp_ms in enumerate(timestamps, start=1):
            temporary_frame = temp_dir / f"frame_{index:03d}.jpg"
            command = [
                ffmpeg, "-nostdin", "-v", "error", "-y",
                "-ss", f"{timestamp_ms / 1000:.3f}", "-i", str(source),
                "-frames:v", "1", "-vf", "scale='min(1280,iw)':-2",
                "-q:v", "3", str(temporary_frame),
            ]
            try:
                subprocess.run(
                    command, check=True, capture_output=True,
                    timeout=timeout_seconds, shell=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError("video frame extraction timed out") from exc
            except subprocess.CalledProcessError as exc:
                raise ValueError("ffmpeg could not decode the requested video frame") from exc

            if not temporary_frame.is_file():
                continue
            size = temporary_frame.stat().st_size
            if size <= 0 or size > _MAX_FRAME_BYTES:
                raise ValueError("extracted frame size is outside the permitted limit")
            final_path = destination / f"frame_{index:03d}_{timestamp_ms}ms.jpg"
            if final_path.exists() or final_path.is_symlink():
                raise FileExistsError(f"refusing to overwrite existing frame: {final_path.name}")
            frame_bytes = temporary_frame.read_bytes()
            digest = hashlib.sha256(frame_bytes).hexdigest()
            shutil.move(str(temporary_frame), final_path)
            frames.append(VideoFrame(timestamp_ms, str(final_path), size, digest))

    return frames
