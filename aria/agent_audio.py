"""Bounded audio transcription adapter for Agent Mode.

The adapter accepts an explicitly injected, trusted local transcription callable.
It does not download models, contact remote services, or claim a transcript when
no provider is configured. WAV metadata is validated before provider invocation.
"""
from __future__ import annotations

import os
from pathlib import Path
import wave
from typing import Any, Callable, Mapping, Sequence

from aria.agent_kernel import PermissionTier, ToolRegistry, ToolSpec

MAX_AUDIO_BYTES = 128 * 1024 * 1024
MAX_DURATION_SECONDS = 30 * 60
MAX_TRANSCRIPT_CHARS = 20_000\nMAX_TRANSCRIPT_SEGMENTS = 2_000\nMAX_SEGMENT_CHARS = 2_000
_ALLOWED_SAMPLE_RATES = {16_000, 24_000, 48_000}


class AudioTranscriptionError(ValueError):
    """Raised when audio is invalid or transcription cannot be completed."""


class AudioTranscriber:
    """Validate workspace WAV files and pass them to an injected local ASR provider."""

    def __init__(
        self,
        workspace: str | os.PathLike[str],
        *,
        transcriber: Callable[[str], str | Sequence[Mapping[str, Any]]] | None = None,
    ) -> None:
        self.root = Path(workspace).expanduser().resolve(strict=True)
        if not self.root.is_dir():
            raise NotADirectoryError("Audio workspace must be a directory")
        if transcriber is not None and not callable(transcriber):
            raise TypeError("transcriber must be callable")
        self.transcriber = transcriber

    def _resolve_audio(self, raw_path: str) -> Path:
        if not isinstance(raw_path, str) or not raw_path or len(raw_path) > 512:
            raise AudioTranscriptionError("A relative workspace WAV path is required")
        candidate = Path(raw_path)
        if candidate.is_absolute() or any(part in {"..", ""} for part in candidate.parts):
            raise AudioTranscriptionError("Only safe relative workspace paths are allowed")
        cursor = self.root
        for part in candidate.parts:
            cursor = cursor / part
            if cursor.is_symlink():
                raise AudioTranscriptionError("Symbolic links are not allowed")
        resolved = (self.root / candidate).resolve(strict=True)
        try:
            resolved.relative_to(self.root)
        except ValueError as exc:
            raise AudioTranscriptionError("Audio path escapes the configured workspace") from exc
        if not resolved.is_file() or resolved.suffix.lower() != ".wav":
            raise AudioTranscriptionError("Only regular WAV files are supported")
        if resolved.stat().st_size <= 44 or resolved.stat().st_size > MAX_AUDIO_BYTES:
            raise AudioTranscriptionError("WAV file is empty or exceeds the 128 MiB limit")
        return resolved

    def inspect(self, relative_path: str) -> dict[str, Any]:
        path = self._resolve_audio(relative_path)
        try:
            with wave.open(str(path), "rb") as audio:
                channels = audio.getnchannels()
                sample_width = audio.getsampwidth()
                sample_rate = audio.getframerate()
                frames = audio.getnframes()
                compression = audio.getcomptype()
        except (wave.Error, EOFError, OSError) as exc:
            raise AudioTranscriptionError("WAV metadata is invalid or unsupported") from exc
        duration = frames / sample_rate if sample_rate else 0
        if channels != 1 or sample_width != 2 or compression != "NONE":
            raise AudioTranscriptionError("Audio must be mono, 16-bit, uncompressed PCM")
        if sample_rate not in _ALLOWED_SAMPLE_RATES:
            raise AudioTranscriptionError("Unsupported sample rate")
        if not 0 < duration <= MAX_DURATION_SECONDS:
            raise AudioTranscriptionError("Audio duration must be at most 30 minutes")
        return {
            "path": relative_path,
            "size_bytes": path.stat().st_size,
            "duration_seconds": duration,
            "sample_rate": sample_rate,
            "channels": channels,
            "sample_width_bytes": sample_width,
            "format": "pcm_s16le",
        }

    def transcribe(self, relative_path: str) -> dict[str, Any]:
        metadata = self.inspect(relative_path)
        if self.transcriber is None:
            return {
                **metadata,
                "status": "provider_not_configured",
                "transcript": None,
                "transcription_performed": False,
            }
        path = self._resolve_audio(relative_path)
        try:
            transcript = self.transcriber(str(path))
        except Exception as exc:
            raise AudioTranscriptionError("The configured transcription provider failed") from exc
        if isinstance(transcript, str):
            if len(transcript) > MAX_TRANSCRIPT_CHARS:
                transcript = transcript[:MAX_TRANSCRIPT_CHARS]
            return {
                **metadata,
                "status": "completed",
                "transcript": transcript,
                "timestamped_segments": None,
                "timestamps_available": False,
                "transcription_performed": True,
            }
        if not isinstance(transcript, Sequence) or isinstance(transcript, (bytes, bytearray)):
            raise AudioTranscriptionError("Transcription provider must return text or timestamped segments")
        if len(transcript) > MAX_TRANSCRIPT_SEGMENTS:
            raise AudioTranscriptionError("Transcription provider returned too many segments")
        segments: list[dict[str, Any]] = []
        previous_start = -1.0
        for item in transcript:
            if not isinstance(item, Mapping):
                raise AudioTranscriptionError("Each transcript segment must be a mapping")
            start, end, text = item.get("start_seconds"), item.get("end_seconds"), item.get("text")
            if (
                isinstance(start, bool) or not isinstance(start, (int, float))
                or isinstance(end, bool) or not isinstance(end, (int, float))
                or not isinstance(text, str) or not text or len(text) > MAX_SEGMENT_CHARS
            ):
                raise AudioTranscriptionError("Transcript segment fields are invalid")
            start_f, end_f = float(start), float(end)
            if not 0 <= start_f <= end_f <= metadata["duration_seconds"] or start_f < previous_start:
                raise AudioTranscriptionError("Transcript segment timestamps are invalid or unordered")
            segments.append({
                "start_seconds": start_f,
                "end_seconds": end_f,
                "text": text,
            })
            previous_start = start_f
        combined = " ".join(segment["text"] for segment in segments)
        if len(combined) > MAX_TRANSCRIPT_CHARS:
            raise AudioTranscriptionError("Combined transcript exceeds the size limit")
        return {
            **metadata,
            "status": "completed",
            "transcript": combined,
            "timestamped_segments": segments,
            "timestamps_available": True,
            "transcription_performed": True,
        }

    def register(self, registry: ToolRegistry) -> None:
        registry.register(ToolSpec(
            "audio.inspect_wav",
            lambda arguments: self.inspect(arguments["path"]),
            PermissionTier.WORKSPACE,
            "Inspect bounded metadata of a local mono PCM WAV file.",
            argument_types={"path": str},
            required_arguments=("path",),
        ))
        registry.register(ToolSpec(
            "audio.transcribe",
            lambda arguments: self.transcribe(arguments["path"]),
            PermissionTier.WORKSPACE,
            "Transcribe a local WAV file using an explicitly configured trusted provider.",
            argument_types={"path": str},
            required_arguments=("path",),
        ))
