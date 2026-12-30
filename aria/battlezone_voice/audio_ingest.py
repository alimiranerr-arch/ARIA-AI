"""Safe local WAV inspection for BattleZ0ne voice asset intake.

Only files inside an explicitly supplied dataset root are read. This validates
container metadata and bytes; it does not transcribe, synthesize, or train.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
import wave

from .dataset import VoiceDatasetRecord, VoiceDatasetError


class VoiceAudioIngestError(ValueError):
    """Raised when an on-disk audio asset fails intake validation."""


@dataclass(frozen=True)
class AudioInspection:
    relative_path: str
    sha256: str
    duration_seconds: float
    sample_rate_hz: int
    channels: int
    sample_width_bytes: int
    frames: int
    audio_format: str = "wav"


def inspect_wav_asset(record: VoiceDatasetRecord, dataset_root: str | Path) -> AudioInspection:
    """Read and verify one WAV file against its approved manifest metadata."""
    try:
        record.validate()
    except VoiceDatasetError as exc:
        raise VoiceAudioIngestError(str(exc)) from exc

    root = Path(dataset_root).expanduser().resolve()
    candidate = (root / record.relative_path).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise VoiceAudioIngestError("asset path resolves outside the dataset root.") from exc

    if not candidate.is_file():
        raise VoiceAudioIngestError("audio asset does not exist or is not a regular file.")
    if candidate.stat().st_size > 200 * 1024 * 1024:
        raise VoiceAudioIngestError("audio asset exceeds the 200 MiB intake limit.")

    digest = hashlib.sha256()
    with candidate.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    actual_hash = digest.hexdigest()

    try:
        with wave.open(str(candidate), "rb") as audio:
            channels = audio.getnchannels()
            sample_rate = audio.getframerate()
            sample_width = audio.getsampwidth()
            frames = audio.getnframes()
            duration = frames / sample_rate if sample_rate else 0.0
            compression = audio.getcomptype()
    except (wave.Error, EOFError, OSError) as exc:
        raise VoiceAudioIngestError("file is not a readable PCM WAV asset.") from exc

    if compression != "NONE":
        raise VoiceAudioIngestError("only uncompressed PCM WAV is supported in this intake stage.")
    if actual_hash.lower() != record.sha256.lower():
        raise VoiceAudioIngestError("SHA-256 does not match the manifest.")
    if channels != record.channels:
        raise VoiceAudioIngestError("channel count does not match the manifest.")
    if sample_rate != record.sample_rate_hz:
        raise VoiceAudioIngestError("sample rate does not match the manifest.")
    if abs(duration - float(record.duration_seconds)) > max(0.02, 1 / sample_rate):
        raise VoiceAudioIngestError("duration does not match the manifest.")
    if record.audio_format.lower() != "wav":
        raise VoiceAudioIngestError("this intake adapter currently supports WAV records only.")

    return AudioInspection(
        relative_path=record.relative_path,
        sha256=actual_hash,
        duration_seconds=duration,
        sample_rate_hz=sample_rate,
        channels=channels,
        sample_width_bytes=sample_width,
        frames=frames,
    )
