import json
import wave

import pytest

from training.audio_transcription import inspect_wav, transcribe_wav


def make_wav(path, *, channels=1, rate=16000, width=2, frames=16000):
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(width)
        wav.setframerate(rate)
        wav.writeframes(b"\0" * frames * channels * width)
    return path


class FakeInfo:
    language = "en"
    language_probability = 0.98


class FakeSegment:
    def __init__(self, start, end, text):
        self.start, self.end, self.text = start, end, text


class FakeModel:
    def transcribe(self, audio, **kwargs):
        assert kwargs["vad_filter"] is True
        assert kwargs["word_timestamps"] is False
        return iter([
            FakeSegment(0.1, 0.8, " Hello ARIA "),
            FakeSegment(0.8, 1.5, "Learn safely."),
        ]), FakeInfo()


def test_inspect_wav_metadata(tmp_path):
    source = make_wav(tmp_path / "speech.wav")
    metadata = inspect_wav(source)
    assert metadata["duration_ms"] == 1000
    assert metadata["sample_rate"] == 16000


@pytest.mark.parametrize(
    "kwargs",
    [{"channels": 2}, {"rate": 8000}, {"width": 1}],
)
def test_rejects_wrong_wav_format(tmp_path, kwargs):
    source = make_wav(tmp_path / "bad.wav", **kwargs)
    with pytest.raises(ValueError, match="mono, 16 kHz, 16-bit"):
        inspect_wav(source)


def test_transcribe_uses_local_model_and_keeps_review_gate(tmp_path):
    audio = make_wav(tmp_path / "speech.wav")
    model_dir = tmp_path / "model"
    model_dir.mkdir()
    (model_dir / "config.json").write_text("{}", encoding="utf-8")
    called = []

    def factory(path):
        called.append(path)
        return FakeModel()

    result = transcribe_wav(audio, model_dir, model_factory=factory)
    assert called == [model_dir.resolve()]
    assert result["detected_language"] == "en"
    assert result["segments"][0] == {
        "start_ms": 100, "end_ms": 800, "text": "Hello ARIA"
    }
    assert result["approved_for_training"] is False
    assert result["review_status"] == "pending"
    json.dumps(result)


def test_requires_existing_local_model_directory(tmp_path):
    audio = make_wav(tmp_path / "speech.wav")
    with pytest.raises(ValueError, match="local model directory"):
        transcribe_wav(audio, tmp_path / "missing")


def test_rejects_invalid_language_code(tmp_path):
    audio = make_wav(tmp_path / "speech.wav")
    model_dir = tmp_path / "model"
    model_dir.mkdir()
    (model_dir / "weights.bin").write_bytes(b"x")
    with pytest.raises(ValueError, match="language"):
        transcribe_wav(audio, model_dir, language="english", model_factory=lambda _: FakeModel())
