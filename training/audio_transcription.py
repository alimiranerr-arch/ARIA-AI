"""Offline, timestamped speech recognition for authorized local audio.

Requires a locally installed faster-whisper package and an already-present
model directory. No model download, network access, dataset approval, or
training is performed by this module.
"""
from __future__ import annotations

import argparse
import json
import wave
from pathlib import Path
from typing import Callable

MAX_AUDIO_BYTES = 1_000_000_000
MAX_DURATION_SECONDS = 2 * 60 * 60
SAMPLE_RATE = 16_000


def inspect_wav(path: str | Path) -> dict[str, int]:
    """Validate the extracted mono 16 kHz WAV and return bounded metadata."""
    source = Path(path).expanduser().resolve(strict=True)
    if not source.is_file() or source.stat().st_size > MAX_AUDIO_BYTES:
        raise ValueError("Audio must be a regular file no larger than 1 GB")
    if source.suffix.lower() != ".wav":
        raise ValueError("Audio input must be a WAV file")
    try:
        with wave.open(str(source), "rb") as wav:
            channels = wav.getnchannels()
            sample_rate = wav.getframerate()
            frames = wav.getnframes()
            width = wav.getsampwidth()
        duration = frames / sample_rate if sample_rate else 0
    except (wave.Error, EOFError) as exc:
        raise ValueError("Invalid or unsupported WAV file") from exc
    if channels != 1 or sample_rate != SAMPLE_RATE or width != 2:
        raise ValueError("WAV must be mono, 16 kHz, 16-bit PCM")
    if frames <= 0 or duration <= 0 or duration > MAX_DURATION_SECONDS:
        raise ValueError("Audio duration must be between 0 and 2 hours")
    return {
        "channels": channels,
        "sample_rate": sample_rate,
        "sample_width_bytes": width,
        "frames": frames,
        "duration_ms": round(duration * 1000),
        "size_bytes": source.stat().st_size,
    }


def _load_local_model(model_dir: Path):
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError(
            "Install faster-whisper to enable local speech recognition"
        ) from exc
    return WhisperModel(
        str(model_dir),
        device="cpu",
        compute_type="int8",
        local_files_only=True,
    )


def transcribe_wav(
    audio_path: str | Path,
    model_dir: str | Path,
    *,
    language: str | None = None,
    model_factory: Callable[[Path], object] | None = None,
) -> dict[str, object]:
    """Transcribe an authorized WAV using a pre-downloaded local Whisper model."""
    audio = Path(audio_path).expanduser().resolve(strict=True)
    metadata = inspect_wav(audio)
    model_path = Path(model_dir).expanduser().resolve(strict=True)
    if not model_path.is_dir() or not any(model_path.iterdir()):
        raise ValueError("model_dir must be a non-empty local model directory")
    if language is not None and (
        not language.isascii() or not language.isalpha() or len(language) not in (2, 3)
    ):
        raise ValueError("language must be a 2- or 3-letter language code")

    factory = model_factory or _load_local_model
    model = factory(model_path)
    segments, info = model.transcribe(
        str(audio),
        language=language,
        beam_size=5,
        word_timestamps=False,
        vad_filter=True,
    )
    cues = []
    for segment in segments:
        start_ms = max(0, round(float(segment.start) * 1000))
        end_ms = min(metadata["duration_ms"], round(float(segment.end) * 1000))
        text = str(segment.text).strip()
        if end_ms < start_ms:
            raise ValueError("Speech recognizer returned invalid timestamps")
        if text:
            cues.append({
                "start_ms": start_ms,
                "end_ms": end_ms,
                "text": text,
            })

    return {
        "audio_path": str(audio),
        "audio_metadata": metadata,
        "model_path": str(model_path),
        "detected_language": getattr(info, "language", None),
        "language_probability": getattr(info, "language_probability", None),
        "segments": cues,
        "review_status": "pending",
        "approved_for_training": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Authorized mono 16 kHz WAV")
    parser.add_argument("--model-dir", type=Path, required=True, help="Existing local Whisper model directory")
    parser.add_argument("--output", type=Path, required=True, help="Output JSON file")
    parser.add_argument("--language", help="Optional language code, e.g. en or tr")
    args = parser.parse_args()
    result = transcribe_wav(args.input, args.model_dir, language=args.language)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Created timestamped transcript: {args.output}")
    print("Review status is pending; training approval remains false.")


if __name__ == "__main__":
    main()
