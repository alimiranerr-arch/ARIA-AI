"""Optional offline Faster-Whisper adapter for timestamped local ASR.

The model directory must already exist on disk. This adapter never downloads
model weights and returns timestamped segments for AudioTranscriber validation.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any


class FasterWhisperLocalTranscriber:
    """Callable ASR adapter backed by an already-installed Faster-Whisper model."""

    def __init__(
        self,
        model_directory: str,
        *,
        device: str = "cpu",
        compute_type: str = "int8",
        beam_size: int = 5,
        model_factory: Any = None,
    ) -> None:
        if not isinstance(model_directory, str) or not model_directory:
            raise ValueError("A local model directory is required")
        model_path = Path(model_directory).expanduser().resolve(strict=True)
        if not model_path.is_dir():
            raise ValueError("Faster-Whisper model must be an existing local directory")
        if not isinstance(device, str) or device not in {"cpu", "cuda"}:
            raise ValueError("device must be cpu or cuda")
        if not isinstance(compute_type, str) or compute_type not in {"int8", "int8_float16", "float16", "float32"}:
            raise ValueError("Unsupported Faster-Whisper compute_type")
        if type(beam_size) is not int or not 1 <= beam_size <= 10:
            raise ValueError("beam_size must be between 1 and 10")
        if model_factory is not None and not callable(model_factory):
            raise TypeError("model_factory must be callable")
        self.model_path = model_path
        self.device = device
        self.compute_type = compute_type
        self.beam_size = beam_size
        self._model_factory = model_factory
        self._model = None
        self.last_language = None
        self.last_language_probability = None

    def _load_model(self):
        if self._model is None:
            factory = self._model_factory
            if factory is None:
                try:
                    from faster_whisper import WhisperModel
                except ImportError as exc:
                    raise RuntimeError(
                        "Install faster-whisper and provide an existing local model directory"
                    ) from exc
                factory = WhisperModel
            self._model = factory(
                str(self.model_path),
                device=self.device,
                compute_type=self.compute_type,
            )
        return self._model

    def __call__(self, audio_path: str) -> list[dict[str, Any]]:
        path = Path(audio_path).expanduser().resolve(strict=True)
        if not path.is_file() or path.suffix.lower() != ".wav":
            raise ValueError("ASR input must be an existing local WAV file")
        model = self._load_model()
        segments, info = model.transcribe(
            str(path),
            beam_size=self.beam_size,
            vad_filter=True,
            word_timestamps=False,
        )
        self.last_language = getattr(info, "language", None)
        self.last_language_probability = getattr(info, "language_probability", None)
        output: list[dict[str, Any]] = []
        for segment in segments:
            text = getattr(segment, "text", "")
            start = getattr(segment, "start", None)
            end = getattr(segment, "end", None)
            if not isinstance(text, str) or not text.strip():
                continue
            if isinstance(start, bool) or not isinstance(start, (int, float)):
                continue
            if isinstance(end, bool) or not isinstance(end, (int, float)):
                continue
            output.append({
                "start_seconds": float(start),
                "end_seconds": float(end),
                "text": text.strip(),
            })
            if len(output) >= 2_000:
                break
        return output
