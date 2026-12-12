import wave
from pathlib import Path

import pytest

from aria.agent_audio import AudioTranscriber, AudioTranscriptionError


def _write_wav(path: Path, *, seconds: int = 1) -> None:
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16_000)
        audio.writeframes(b"\x00\x00" * 16_000 * seconds)


def test_audio_transcriber_accepts_timestamped_segments(tmp_path: Path):
    _write_wav(tmp_path / "voice.wav")
    transcriber = AudioTranscriber(
        tmp_path,
        transcriber=lambda _path: [
            {"start_seconds": 0.1, "end_seconds": 0.6, "text": "Add a bevel modifier."},
            {"start_seconds": 0.7, "end_seconds": 0.9, "text": "Adjust the width."},
        ],
    )

    result = transcriber.transcribe("voice.wav")

    assert result["timestamps_available"] is True
    assert result["timestamped_segments"][0]["start_seconds"] == 0.1
    assert result["transcript"] == "Add a bevel modifier. Adjust the width."


def test_audio_transcriber_does_not_invent_timestamps_for_plain_text(tmp_path: Path):
    _write_wav(tmp_path / "voice.wav")
    transcriber = AudioTranscriber(tmp_path, transcriber=lambda _path: "Add a bevel modifier.")

    result = transcriber.transcribe("voice.wav")

    assert result["timestamps_available"] is False
    assert result["timestamped_segments"] is None


def test_audio_transcriber_rejects_out_of_range_segments(tmp_path: Path):
    _write_wav(tmp_path / "voice.wav")
    transcriber = AudioTranscriber(
        tmp_path,
        transcriber=lambda _path: [
            {"start_seconds": 0.8, "end_seconds": 1.2, "text": "Out of range."},
        ],
    )

    with pytest.raises(AudioTranscriptionError, match="timestamps"):
        transcriber.transcribe("voice.wav")
