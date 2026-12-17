"""Permission-aware local video inspection and media extraction.

This module processes only a local file explicitly supplied by the caller.
It does not download media, fetch captions, perform speech recognition, or train
model weights. FFmpeg/ffprobe must be installed separately.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

SUPPORTED_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".avi"}
MAX_FILE_BYTES = 1_000_000_000
MAX_DURATION_SECONDS = 2 * 60 * 60
SCENE_TIMESTAMP_PATTERN = re.compile(r"pts_time:([0-9]+(?:\\.[0-9]+)?)")


@dataclass(frozen=True)
class VideoMetadata:
    path: str
    size_bytes: int
    sha256: str
    duration_seconds: float
    width: int
    height: int
    video_codec: str | None
    audio_codec: str | None


def _sha256_file(path: Path) -> str:
    """Hash a file incrementally so large videos are not loaded into memory."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _run(command: list[str], timeout: int) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            command, check=True, capture_output=True, text=True, timeout=timeout
        )
    except FileNotFoundError as exc:
        raise RuntimeError(f"Required media executable not found: {command[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Media operation exceeded its time limit") from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "")[-1000:]
        raise RuntimeError(f"Media operation failed: {detail}") from exc


def inspect_video(path: str | Path) -> VideoMetadata:
    """Read bounded metadata and hash a caller-provided local video."""
    source = Path(path).expanduser().resolve(strict=True)
    if not source.is_file():
        raise ValueError("Video path must point to a regular file")
    if source.suffix.lower() not in SUPPORTED_SUFFIXES:
        raise ValueError("Unsupported video file extension")
    size = source.stat().st_size
    if size <= 0 or size > MAX_FILE_BYTES:
        raise ValueError("Video file is empty or exceeds the 1 GB limit")

    probe = shutil.which("ffprobe")
    if not probe:
        raise RuntimeError("ffprobe is required; install FFmpeg first")
    result = _run(
        [
            probe, "-v", "error", "-show_entries",
            "format=duration:stream=codec_type,codec_name,width,height",
            "-of", "json", str(source),
        ],
        timeout=30,
    )
    try:
        payload = json.loads(result.stdout)
        duration = float(payload["format"]["duration"])
        streams = payload.get("streams", [])
        video = next(item for item in streams if item.get("codec_type") == "video")
        audio = next((item for item in streams if item.get("codec_type") == "audio"), None)
        width, height = int(video["width"]), int(video["height"])
    except (KeyError, TypeError, ValueError, StopIteration, json.JSONDecodeError) as exc:
        raise ValueError("Media file has invalid or incomplete stream metadata") from exc
    if duration <= 0 or duration > MAX_DURATION_SECONDS:
        raise ValueError("Video duration must be between 0 and 2 hours")
    if width <= 0 or height <= 0 or width * height > 33_177_600:
        raise ValueError("Video dimensions are invalid or exceed the pixel limit")

    return VideoMetadata(
        path=str(source), size_bytes=size, sha256=_sha256_file(source),
        duration_seconds=duration, width=width, height=height,
        video_codec=video.get("codec_name"),
        audio_codec=audio.get("codec_name") if audio else None,
    )


def extract_video_assets(
    metadata: VideoMetadata,
    output_dir: str | Path,
    *,
    frame_interval_seconds: int = 10,
    max_frames: int = 120,
    extraction_mode: str = "normal",
    sampling_mode: str = "uniform",
    scene_threshold: float = 0.25,
) -> dict[str, object]:
    """Extract bounded frames/audio; Turbo overlaps independent FFmpeg jobs.

    Scene sampling uses FFmpeg's scene-change score as a heuristic. It is not
    semantic understanding and can miss subtle instructional changes.
    """
    if not 1 <= frame_interval_seconds <= 300:
        raise ValueError("frame_interval_seconds must be between 1 and 300")
    if not 1 <= max_frames <= 120:
        raise ValueError("max_frames must be between 1 and 120")
    if extraction_mode not in {"normal", "turbo"}:
        raise ValueError("extraction_mode must be 'normal' or 'turbo'")
    if sampling_mode not in {"uniform", "scene"}:
        raise ValueError("sampling_mode must be 'uniform' or 'scene'")
    if not 0.05 <= scene_threshold <= 0.95:
        raise ValueError("scene_threshold must be between 0.05 and 0.95")
    source = Path(metadata.path).resolve(strict=True)
    if not source.is_file() or source.stat().st_size != metadata.size_bytes:
        raise ValueError("Source file changed after inspection")
    if _sha256_file(source) != metadata.sha256:
        raise ValueError("Source file content changed after inspection")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required; install FFmpeg first")

    destination = Path(output_dir).expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=True)
    frames_dir = destination / "frames"
    frames_dir.mkdir(exist_ok=True)
    frame_pattern = frames_dir / "frame_%04d.jpg"
    audio_path: Path | None = None
    candidate = destination / "audio_16khz_mono.wav"

    if sampling_mode == "scene":
        video_filter = (
            f"select='eq(n,0)+gt(scene,{scene_threshold})',"
            "showinfo,scale=640:-2"
        )
        frame_command = [
            ffmpeg, "-nostdin", "-v", "info", "-i", str(source),
            "-vf", video_filter, "-fps_mode", "vfr",
            "-frames:v", str(max_frames), "-q:v", "4", "-y", str(frame_pattern),
        ]
    else:
        frame_command = [
            ffmpeg, "-nostdin", "-v", "error", "-i", str(source),
            "-vf", f"fps=1/{frame_interval_seconds},scale=640:-2",
            "-frames:v", str(max_frames), "-q:v", "4", "-y", str(frame_pattern),
        ]

    frame_result: subprocess.CompletedProcess[str] | None = None

    def extract_frames() -> None:
        nonlocal frame_result
        frame_result = _run(frame_command, timeout=300)

    def extract_audio() -> None:
        _run(
            [
                ffmpeg, "-nostdin", "-v", "error", "-i", str(source),
                "-vn", "-ac", "1", "-ar", "16000", "-t",
                str(MAX_DURATION_SECONDS), "-y", str(candidate),
            ],
            timeout=300,
        )

    if metadata.audio_codec and extraction_mode == "turbo":
        # Two workers are a fixed, bounded limit: one video and one audio job.
        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="aria-media") as pool:
            frame_future = pool.submit(extract_frames)
            audio_future = pool.submit(extract_audio)
            frame_future.result()
            audio_future.result()
    else:
        extract_frames()
        if metadata.audio_codec:
            extract_audio()

    frames = sorted(frames_dir.glob("frame_*.jpg"))
    if len(frames) > max_frames:
        raise RuntimeError("Frame extractor exceeded the configured frame limit")
    if metadata.audio_codec and candidate.is_file():
        audio_path = candidate

    scene_timestamps: list[float] = []
    if sampling_mode == "scene" and frame_result is not None:
        scene_timestamps = [
            float(value) for value in SCENE_TIMESTAMP_PATTERN.findall(frame_result.stderr)
        ]
        if len(scene_timestamps) > len(frames):
            scene_timestamps = scene_timestamps[:len(frames)]

    return {
        "source_sha256": metadata.sha256,
        "frame_interval_seconds": frame_interval_seconds,
        "extraction_mode": extraction_mode,
        "sampling_mode": sampling_mode,
        "scene_threshold": scene_threshold if sampling_mode == "scene" else None,
        "frame_timestamps_seconds": scene_timestamps if sampling_mode == "scene" else [],
        "parallel_jobs": 2 if metadata.audio_codec and extraction_mode == "turbo" else 1,
        "frames": [str(item) for item in frames],
        "audio_wav": str(audio_path) if audio_path else None,
        "speech_recognition": "not_run",
        "training_approval": "pending",
    }


def metadata_to_dict(metadata: VideoMetadata) -> dict[str, object]:
    """Return a JSON-serializable provenance record."""
    return asdict(metadata)
