from pathlib import Path
from types import SimpleNamespace

import pytest

from aria.agent_whisper_local import FasterWhisperLocalTranscriber


class FakeWhisperModel:
    def __init__(self):
        self.called_with = None

    def transcribe(self, audio_path, **kwargs):
        self.called_with = (audio_path, kwargs)
        return [
            SimpleNamespace(start=0.2, end=0.8, text=" Add a bevel modifier. "),
            SimpleNamespace(start=0.9, end=1.2, text=" Adjust its width. "),
        ], SimpleNamespace(language="en")


def test_faster_whisper_adapter_uses_existing_local_model_and_returns_segments(tmp_path: Path):
    model_dir = tmp_path / "model"
    model_dir.mkdir()
    audio = tmp_path / "voice.wav"
    audio.write_bytes(b"placeholder-wav")
    fake_model = FakeWhisperModel()
    factory_calls = []

    def factory(path, **kwargs):
        factory_calls.append((path, kwargs))
        return fake_model

    adapter = FasterWhisperLocalTranscriber(
        str(model_dir),
        model_factory=factory,
    )

    result = adapter(str(audio))

    assert len(factory_calls) == 1
    assert result[0] == {
        "start_seconds": 0.2,
        "end_seconds": 0.8,
        "text": "Add a bevel modifier.",
    }
    assert fake_model.called_with[1]["vad_filter"] is True


def test_faster_whisper_adapter_rejects_missing_model_directory(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        FasterWhisperLocalTranscriber(str(tmp_path / "not-installed"))
