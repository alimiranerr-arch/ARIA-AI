"""Optional local speech recognition for ARIA Agent Mode.

Uses faster-whisper only with an already-present local model directory. No model
download, remote service, microphone capture, or audio upload is performed here.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any


class FasterWhisperLocalProvider:
    """Callable AudioTranscriber backend backed by an existing local Whisper model."""

    def __init__(
        self,
        model_path: str,
        *,
        device: str = "cpu",
        compute_type: str = "int8",
        language: str | None = None,
        beam_size: int = 5,
        vad_filter: bool = True,
    ) -> None:
        path = Path(model_path).expanduser().resolve(strict=True)
        if not path.is_dir():
            raise ValueError("Whisper model_path must be an existing local model directory")
        if device not in {"cpu", "cuda"}:
            raise ValueError("device must be cpu or cuda")
        if compute_type not in {"int8", "int8_float16", "float16", "float32"}:
            raise ValueError("Unsupported faster-whisper compute_type")
        if language is not None and (not isinstance(language, str) or len(language) != 2):
            raise ValueError("language must be a two-letter language code or None")
        if type(beam_size) is not int or not 1 <= beam_size <= 10:
            raise ValueError("beam_size must be between 1 and 10")
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise RuntimeError(
                "Install faster-whisper in the ARIA environment before configuring local ASR"
            ) from exc
        self.model = WhisperModel(
            str(path),
            device=device,
            compute_type=compute_type,
            local_files_only=True,
        )
        self.language = language
        self.beam_size = beam_size
        self.vad_filter = vad_filter
        self.last_language: str | None = None
        self.last_language_probability: float | None = None
        self.last_segments: list[dict[str, Any]] = []

    def __call__(self, wav_path: str) -> list[dict[str, Any]]:
        segments, info = self.model.transcribe(
            wav_path,
            language=self.language,
            beam_size=self.beam_size,
            vad_filter=self.vad_filter,
            word_timestamps=False,
            condition_on_previous_text=False,
        )
        self.last_language = getattr(info, "language", None)
        probability = getattr(info, "language_probability", None)
        self.last_language_probability = (
            float(probability) if isinstance(probability, (int, float)) else None
        )
        output: list[dict[str, Any]] = []
        for segment in segments:
            text = str(getattr(segment, "text", "")).strip()
            if not text:
                continue
            output.append({
                "start_seconds": float(segment.start),
                "end_seconds": float(segment.end),
                "text": text,
            })
        self.last_segments = output
        return output
