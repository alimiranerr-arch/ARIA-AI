"""Local video intake and timestamped frame extraction for Agent Mode.

This module performs bounded media preprocessing only. It does not interpret
frames, transcribe audio, fetch remote videos, or claim semantic understanding.
FFmpeg/ffprobe executables are trusted local dependencies supplied by the app.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
import os
import re
from pathlib import Path
import shutil
import subprocess
from typing import Any, Sequence

from aria.agent_kernel import PermissionTier, ToolRegistry, ToolSpec

MAX_VIDEO_BYTES = 500 * 1024 * 1024
MAX_DURATION_SECONDS = 30 * 60
MAX_DIMENSION = 4096
MAX_FRAMES = 600
MAX_FRAME_OUTPUT_BYTES = 256 * 1024 * 1024
MAX_FRAME_BYTES = 1 * 1024 * 1024
ALLOWED_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".avi"}


class VideoIntakeError(ValueError):
    """Raised when a local video cannot be safely processed."""


@dataclass(frozen=True)
class VideoMetadata:
    path: str
    size_bytes: int
    duration_seconds: float
    width: int
    height: int
    has_audio: bool
    video_codec: str | None
    audio_codec: str | None


class VideoIntake:
    """Process user-authorized local video files inside one configured workspace."""

    def __init__(
        self,
        workspace: str | os.PathLike[str],
        *,
        ffmpeg: str = "ffmpeg",
        ffprobe: str = "ffprobe",
        timeout_seconds: int = 60,
    ) -> None:
        root = Path(workspace).expanduser().resolve(strict=True)
        if not root.is_dir():
            raise NotADirectoryError("Video workspace must be a directory")
        if not isinstance(ffmpeg, str) or not ffmpeg or not isinstance(ffprobe, str) or not ffprobe:
            raise ValueError("FFmpeg executable names must be non-empty strings")
        if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 300:
            raise ValueError("timeout_seconds must be between 1 and 300")
        self.root = root
        self.ffmpeg = ffmpeg
        self.ffprobe = ffprobe
        self.timeout_seconds = timeout_seconds

    def _workspace_path(self, raw: str, *, must_exist: bool) -> Path:
        if not isinstance(raw, str) or not raw or len(raw) > 512:
            raise VideoIntakeError("A relative workspace path is required")
        candidate = Path(raw)
        if candidate.is_absolute() or any(part in {"..", ""} for part in candidate.parts):
            raise VideoIntakeError("Only safe relative workspace paths are allowed")
        cursor = self.root
        for part in candidate.parts:
            cursor = cursor / part
            if cursor.is_symlink():
                raise VideoIntakeError("Symbolic links are not allowed in video workspace paths")
        resolved = (self.root / candidate).resolve(strict=must_exist)
        try:
            resolved.relative_to(self.root)
        except ValueError as exc:
            raise VideoIntakeError("Path escapes the configured workspace") from exc
        if must_exist and (candidate.is_symlink() or not resolved.is_file()):
            raise VideoIntakeError("Input must be a regular, non-symlink video file")
        return resolved

    def probe(self, relative_path: str) -> VideoMetadata:
        path = self._workspace_path(relative_path, must_exist=True)
        if path.suffix.lower() not in ALLOWED_SUFFIXES:
            raise VideoIntakeError("Unsupported video file extension")
        size = path.stat().st_size
        if size <= 0 or size > MAX_VIDEO_BYTES:
            raise VideoIntakeError("Video must be between 1 byte and 500 MiB")
        try:
            completed = subprocess.run(
                [self.ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                check=False, timeout=self.timeout_seconds, shell=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise VideoIntakeError("ffprobe could not inspect this video") from exc
        if completed.returncode != 0 or len(completed.stdout) > 1_000_000:
            raise VideoIntakeError("Video metadata could not be read")
        try:
            payload = json.loads(completed.stdout.decode("utf-8"))
            streams = payload["streams"]
            video_stream = next(s for s in streams if s.get("codec_type") == "video")
            audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
            duration = float(payload["format"]["duration"])
            width = int(video_stream["width"])
            height = int(video_stream["height"])
        except (ValueError, TypeError, KeyError, StopIteration, UnicodeDecodeError) as exc:
            raise VideoIntakeError("Video metadata is incomplete or invalid") from exc
        if not (0 < duration <= MAX_DURATION_SECONDS):
            raise VideoIntakeError("Video duration exceeds the 30-minute intake limit")
        if not (0 < width <= MAX_DIMENSION and 0 < height <= MAX_DIMENSION):
            raise VideoIntakeError("Video dimensions exceed the supported limit")
        return VideoMetadata(
            path=relative_path, size_bytes=size, duration_seconds=duration,
            width=width, height=height, has_audio=audio_stream is not None,
            video_codec=video_stream.get("codec_name"),
            audio_codec=audio_stream.get("codec_name") if audio_stream else None,
        )

    def extract_frames(
        self, relative_path: str, output_directory: str, *,
        interval_seconds: int = 2, max_frames: int = 300,
    ) -> dict[str, Any]:
        metadata = self.probe(relative_path)
        if type(interval_seconds) is not int or not 1 <= interval_seconds <= 30:
            raise VideoIntakeError("interval_seconds must be between 1 and 30")
        if type(max_frames) is not int or not 1 <= max_frames <= MAX_FRAMES:
            raise VideoIntakeError(f"max_frames must be between 1 and {MAX_FRAMES}")
        source = self._workspace_path(relative_path, must_exist=True)
        output = self._workspace_path(output_directory, must_exist=False)
        if output == self.root or output.exists():
            raise VideoIntakeError("Output directory must be a new workspace directory")
        if not output.parent.is_dir():
            raise VideoIntakeError("Output parent directory must already exist inside the workspace")
        output.mkdir(mode=0o700)
        effective_interval = max(
            interval_seconds,
            math.ceil(metadata.duration_seconds / max_frames),
        )
        pattern = output / "frame-%04d.jpg"
        fps_filter = f"fps=1/{effective_interval},scale='min(1920,iw)':-2,showinfo"
        try:
            completed = subprocess.run(
                [self.ffmpeg, "-nostdin", "-v", "info", "-i", str(source),
                 "-vf", fps_filter, "-frames:v", str(max_frames), "-q:v", "4", "-n", str(pattern)],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                check=False,
                timeout=max(self.timeout_seconds, min(300, int(metadata.duration_seconds) + 30)),
                shell=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            shutil.rmtree(output, ignore_errors=True)
            raise VideoIntakeError("Frame extraction could not be completed") from exc
        frames = sorted(output.glob("frame-*.jpg"))
        total_frame_bytes = sum(frame.stat().st_size for frame in frames)
        log = completed.stderr.decode("utf-8", errors="replace") if completed.stderr else ""
        timestamps = [
            float(value) for value in re.findall(r"pts_time:([+-]?(?:\d+(?:\.\d*)?|\.\d+))", log)
        ]
        if (
            completed.returncode != 0 or not frames or len(frames) > max_frames
            or total_frame_bytes > MAX_FRAME_OUTPUT_BYTES
            or any(frame.stat().st_size > MAX_FRAME_BYTES for frame in frames)
            or len(timestamps) != len(frames)
            or any(not 0 <= stamp <= metadata.duration_seconds for stamp in timestamps)
        ):
            shutil.rmtree(output, ignore_errors=True)
            raise VideoIntakeError("Frame extraction failed or exact frame timestamps were unavailable")
        frame_records = [
            {
                "path": (output / frame.name).relative_to(self.root).as_posix(),
                "timestamp_seconds": timestamp,
            }
            for frame, timestamp in zip(frames, timestamps)
        ]
        return {
            "source": relative_path,
            "output_directory": output.relative_to(self.root).as_posix(),
            "frame_count": len(frames),
            "interval_seconds": effective_interval,
            "requested_interval_seconds": interval_seconds,
            "timestamps_seconds": timestamps,
            "frames": frame_records,
            "semantic_analysis": "not_performed",
        }


    def extract_frames_scene_aware(
        self,
        relative_path: str,
        output_directory: str,
        *,
        interval_seconds: int = 2,
        max_frames: int = 300,
        scene_threshold: float = 0.12,
        focus_timestamps: Sequence[float] = (),
    ) -> dict[str, Any]:
        """Combine uniform, scene-change, and question-focused evidence frames."""
        if type(max_frames) is not int or not 1 <= max_frames <= MAX_FRAMES:
            raise VideoIntakeError(f"max_frames must be between 1 and {MAX_FRAMES}")
        if (
            isinstance(scene_threshold, bool)
            or not isinstance(scene_threshold, (int, float))
            or not 0.05 <= float(scene_threshold) <= 0.9
        ):
            raise VideoIntakeError("scene_threshold must be between 0.05 and 0.9")
        if not isinstance(focus_timestamps, Sequence) or isinstance(focus_timestamps, (str, bytes)):
            raise VideoIntakeError("focus_timestamps must be a sequence of timestamps")
        if len(focus_timestamps) > 20:
            raise VideoIntakeError("At most 20 question-focused timestamps are allowed")

        metadata = self.probe(relative_path)
        clean_focus: list[float] = []
        for value in focus_timestamps:
            if (
                isinstance(value, bool) or not isinstance(value, (int, float))
                or not math.isfinite(float(value))
                or not 0 <= float(value) <= metadata.duration_seconds
            ):
                raise VideoIntakeError("A question-focused timestamp is invalid")
            stamp = float(value)
            if not any(abs(stamp - prior) < 0.5 for prior in clean_focus):
                clean_focus.append(stamp)

        focus_budget = min(len(clean_focus), max_frames // 4)
        clean_focus = clean_focus[:focus_budget]
        remaining_budget = max_frames - focus_budget
        uniform_budget = remaining_budget if remaining_budget == 1 else max(1, remaining_budget // 2)
        scene_budget = remaining_budget - uniform_budget
        base = self.extract_frames(
            relative_path,
            output_directory,
            interval_seconds=interval_seconds,
            max_frames=uniform_budget,
        )
        source = self._workspace_path(relative_path, must_exist=True)
        output = self._workspace_path(output_directory, must_exist=False)
        if not output.is_dir():
            raise VideoIntakeError("Scene-aware output directory is unavailable")

        scene_records: list[dict[str, Any]] = []
        if scene_budget > 0:
            scene_dir = output / "scene-changes"
            if scene_dir.exists() or scene_dir.is_symlink():
                shutil.rmtree(output, ignore_errors=True)
                raise VideoIntakeError("Scene-change output directory already exists")
            scene_dir.mkdir(mode=0o700)
            pattern = scene_dir / "scene-%04d.jpg"
            scene_filter = (
                f"select='gt(scene,{float(scene_threshold):.3f})',"
                "scale='min(1920,iw)':-2,showinfo"
            )
            try:
                completed = subprocess.run(
                    [
                        self.ffmpeg, "-nostdin", "-v", "info", "-i", str(source),
                        "-vf", scene_filter, "-vsync", "vfr",
                        "-frames:v", str(scene_budget), "-q:v", "4", "-n", str(pattern),
                    ],
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    check=False,
                    timeout=max(self.timeout_seconds, min(300, int(metadata.duration_seconds) + 30)),
                    shell=False,
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                shutil.rmtree(output, ignore_errors=True)
                raise VideoIntakeError("Scene-change detection could not be completed") from exc
            scene_files = sorted(scene_dir.glob("scene-*.jpg"))
            scene_log = completed.stderr.decode("utf-8", errors="replace") if completed.stderr else ""
            scene_timestamps = [
                float(value) for value in re.findall(
                    r"pts_time:([+-]?(?:\\d+(?:\\.\\d*)?|\\.\\d+))", scene_log
                )
            ]
            if (
                completed.returncode != 0
                or len(scene_files) != len(scene_timestamps)
                or len(scene_files) > scene_budget
                or any(not 0 <= stamp <= metadata.duration_seconds for stamp in scene_timestamps)
                or any(path.stat().st_size > MAX_FRAME_BYTES for path in scene_files)
            ):
                shutil.rmtree(output, ignore_errors=True)
                raise VideoIntakeError("Scene-change extraction failed or timestamps were unavailable")
            scene_records = [
                {
                    "path": path.relative_to(self.root).as_posix(),
                    "timestamp_seconds": stamp,
                    "kind": "scene_change",
                }
                for path, stamp in zip(scene_files, scene_timestamps)
            ]

        focus_records: list[dict[str, Any]] = []
        for index, requested_stamp in enumerate(clean_focus):
            target = output / f"focus-{index + 1:03d}.jpg"
            try:
                focused = subprocess.run(
                    [
                        self.ffmpeg, "-nostdin", "-v", "info",
                        "-ss", f"{requested_stamp:.3f}", "-i", str(source),
                        "-frames:v", "1", "-vf", "scale='min(1920,iw)':-2,showinfo",
                        "-q:v", "4", "-n", str(target),
                    ],
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    check=False, timeout=self.timeout_seconds, shell=False,
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                shutil.rmtree(output, ignore_errors=True)
                raise VideoIntakeError("Question-focused frame extraction failed") from exc
            focus_log = focused.stderr.decode("utf-8", errors="replace") if focused.stderr else ""
            focus_times = re.findall(
                r"pts_time:([+-]?(?:\\d+(?:\\.\\d*)?|\\.\\d+))", focus_log
            )
            if (
                focused.returncode != 0 or not target.is_file()
                or target.stat().st_size <= 0 or target.stat().st_size > MAX_FRAME_BYTES
                or len(focus_times) != 1
            ):
                shutil.rmtree(output, ignore_errors=True)
                raise VideoIntakeError("Question-focused frame timestamp could not be verified")
            actual_stamp = float(focus_times[0])
            if not 0 <= actual_stamp <= metadata.duration_seconds:
                shutil.rmtree(output, ignore_errors=True)
                raise VideoIntakeError("Question-focused frame timestamp is outside the video")
            focus_records.append({
                "path": target.relative_to(self.root).as_posix(),
                "timestamp_seconds": actual_stamp,
                "kind": "question_focus",
                "requested_timestamp_seconds": requested_stamp,
            })

        uniform_records = [{**frame, "kind": "uniform"} for frame in base["frames"]]
        combined = sorted(
            uniform_records + scene_records + focus_records,
            key=lambda frame: frame["timestamp_seconds"],
        )
        deduplicated: list[dict[str, Any]] = []
        for frame in combined:
            if (
                deduplicated
                and abs(frame["timestamp_seconds"] - deduplicated[-1]["timestamp_seconds"]) < 0.25
            ):
                # Prefer the question-focused evidence when two samplers overlap.
                if frame.get("kind") == "question_focus":
                    deduplicated[-1] = frame
                continue
            deduplicated.append(frame)
        total_bytes = sum((self.root / frame["path"]).stat().st_size for frame in deduplicated)
        if (
            len(deduplicated) > max_frames
            or total_bytes > MAX_FRAME_OUTPUT_BYTES
            or any((self.root / frame["path"]).stat().st_size > MAX_FRAME_BYTES for frame in deduplicated)
        ):
            shutil.rmtree(output, ignore_errors=True)
            raise VideoIntakeError("Combined evidence frames exceeded the output budget")

        return {
            **base,
            "frame_count": len(deduplicated),
            "frames": deduplicated,
            "timestamps_seconds": [frame["timestamp_seconds"] for frame in deduplicated],
            "scene_frames_added": len(scene_records),
            "question_focus_frames_added": len(focus_records),
            "question_focus_timestamps": clean_focus,
            "sampling_strategy": (
                "uniform_plus_scene_changes_plus_question_focus"
                if focus_records else "uniform_plus_scene_changes"
            ),
            "scene_threshold": float(scene_threshold),
        }


    def extract_audio(
        self, relative_path: str, output_file: str, *, sample_rate: int = 16000,
    ) -> dict[str, Any]:
        """Extract a bounded mono PCM audio track for a later ASR adapter."""
        metadata = self.probe(relative_path)
        if not metadata.has_audio:
            raise VideoIntakeError("The selected video has no audio stream")
        if type(sample_rate) is not int or sample_rate not in {16000, 24000, 48000}:
            raise VideoIntakeError("sample_rate must be 16000, 24000, or 48000")
        source = self._workspace_path(relative_path, must_exist=True)
        target = self._workspace_path(output_file, must_exist=False)
        if target.suffix.lower() != ".wav" or target.exists():
            raise VideoIntakeError("Audio output must be a new .wav file")
        if not target.parent.is_dir():
            raise VideoIntakeError("Audio output parent directory must already exist inside the workspace")
        try:
            completed = subprocess.run(
                [self.ffmpeg, "-nostdin", "-v", "error", "-i", str(source),
                 "-map", "0:a:0", "-vn", "-ac", "1", "-ar", str(sample_rate),
                 "-c:a", "pcm_s16le", "-n", str(target)],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                check=False,
                timeout=max(self.timeout_seconds, min(300, int(metadata.duration_seconds) + 30)),
                shell=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            target.unlink(missing_ok=True)
            raise VideoIntakeError("Audio extraction could not be completed") from exc
        if completed.returncode != 0 or not target.is_file() or target.stat().st_size > 128 * 1024 * 1024:
            target.unlink(missing_ok=True)
            raise VideoIntakeError("Audio extraction failed or exceeded the output limit")
        return {
            "source": relative_path,
            "audio_file": target.relative_to(self.root).as_posix(),
            "sample_rate": sample_rate,
            "channels": 1,
            "format": "pcm_s16le",
            "transcription": "not_performed",
        }

    def register(self, registry: ToolRegistry) -> None:
        registry.register(ToolSpec(
            "video.probe", lambda args: self._metadata_dict(self.probe(args["path"])),
            PermissionTier.WORKSPACE, "Inspect a local video's bounded technical metadata.",
            argument_types={"path": str}, required_arguments=("path",),
        ))
        registry.register(ToolSpec(
            "video.extract_frames", lambda args: self.extract_frames(
                args["relative_path"], args["output_directory"],
                interval_seconds=args.get("interval_seconds", 2),
                max_frames=args.get("max_frames", 300),
            ), PermissionTier.WORKSPACE,
            "Extract bounded timestamped frames from a local video.",
            argument_types={
                "relative_path": str, "output_directory": str,
                "interval_seconds": int, "max_frames": int,
            },
            required_arguments=("relative_path", "output_directory"),
        ))
        registry.register(ToolSpec(
            "video.extract_audio", lambda args: self.extract_audio(
                args["relative_path"], args["output_file"],
                sample_rate=args.get("sample_rate", 16000),
            ), PermissionTier.WORKSPACE,
            "Extract a bounded mono WAV audio track for a later transcription adapter.",
            argument_types={"relative_path": str, "output_file": str, "sample_rate": int},
            required_arguments=("relative_path", "output_file"),
        ))

    @staticmethod
    def _metadata_dict(metadata: VideoMetadata) -> dict[str, Any]:
        return {
            "path": metadata.path, "size_bytes": metadata.size_bytes,
            "duration_seconds": metadata.duration_seconds, "width": metadata.width,
            "height": metadata.height, "has_audio": metadata.has_audio,
            "video_codec": metadata.video_codec, "audio_codec": metadata.audio_codec,
            "semantic_analysis": "not_performed",
        }
