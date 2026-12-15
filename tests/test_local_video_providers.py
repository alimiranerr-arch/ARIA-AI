from pathlib import Path
import json
import urllib.request

import pytest

from training.local_video_providers import (
    FasterWhisperSpeechProvider,
    OllamaVisionProvider,
)


def test_vision_provider_rejects_non_loopback_endpoint():
    with pytest.raises(ValueError, match="loopback"):
        OllamaVisionProvider("vision", endpoint="http://example.com/api/generate")


def test_vision_provider_rejects_credentials_and_wrong_path():
    with pytest.raises(ValueError):
        OllamaVisionProvider("vision", endpoint="http://user:pass@127.0.0.1/api/generate")
    with pytest.raises(ValueError):
        OllamaVisionProvider("vision", endpoint="http://127.0.0.1:11434/api/chat")


def test_vision_provider_bounds_settings():
    with pytest.raises(ValueError):
        OllamaVisionProvider("vision", timeout_seconds=0)
    with pytest.raises(ValueError):
        OllamaVisionProvider("vision", max_frame_bytes=8_000_001)


def test_vision_provider_posts_frame_and_parses_response(tmp_path, monkeypatch):
    frame = tmp_path / "frame.jpg"
    frame.write_bytes(b"fake-jpeg")
    provider = OllamaVisionProvider("vision-model")

    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self, size=-1):
            return json.dumps({"response": "A code editor is visible."}).encode()

    class Opener:
        def open(self, request, timeout):
            assert timeout == provider.timeout_seconds
            payload = json.loads(request.data.decode())
            assert payload["model"] == "vision-model"
            assert payload["stream"] is False
            assert payload["images"]
            return Response()

    def build_opener(*handlers):
        assert any(isinstance(h, urllib.request.ProxyHandler) for h in handlers)
        assert any(isinstance(h, urllib.request.HTTPRedirectHandler) for h in handlers)
        return Opener()

    monkeypatch.setattr(urllib.request, "build_opener", build_opener)
    assert provider.describe_frame(frame, timestamp_ms=1200) == "A code editor is visible."


def test_vision_provider_rejects_empty_model_output(tmp_path, monkeypatch):
    frame = tmp_path / "frame.jpg"
    frame.write_bytes(b"fake-jpeg")

    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self, size=-1): return b'{"response":"  "}'

    class Opener:
        def open(self, request, timeout): return Response()

    monkeypatch.setattr(urllib.request, "build_opener", lambda *args: Opener())
    with pytest.raises(ValueError, match="empty visual description"):
        OllamaVisionProvider("vision").describe_frame(frame, timestamp_ms=0)


def test_vision_provider_rejects_missing_and_oversized_frames(tmp_path):
    provider = OllamaVisionProvider("vision")
    with pytest.raises(ValueError, match="regular"):
        provider.describe_frame(tmp_path / "missing.jpg", timestamp_ms=0)
    frame = tmp_path / "large.jpg"
    frame.write_bytes(b"x" * 10)
    small_limit = OllamaVisionProvider("vision", max_frame_bytes=5)
    with pytest.raises(ValueError, match="size"):
        small_limit.describe_frame(frame, timestamp_ms=0)


def test_vision_provider_rejects_invalid_timestamp(tmp_path):
    frame = tmp_path / "frame.jpg"
    frame.write_bytes(b"fake-jpeg")
    with pytest.raises(ValueError, match="timestamp"):
        OllamaVisionProvider("vision").describe_frame(frame, timestamp_ms=True)


def test_whisper_provider_validates_configuration(tmp_path):
    model_dir = tmp_path / "whisper"
    model_dir.mkdir()
    (model_dir / "model.bin").write_bytes(b"weights")
    with pytest.raises(ValueError):
        FasterWhisperSpeechProvider("")
    with pytest.raises(ValueError, match="local model directory"):
        FasterWhisperSpeechProvider("small")
    with pytest.raises(ValueError):
        FasterWhisperSpeechProvider(str(model_dir), device="tpu")
    with pytest.raises(ValueError):
        FasterWhisperSpeechProvider(str(model_dir), beam_size=0)
    with pytest.raises(ValueError, match="model.bin"):
        FasterWhisperSpeechProvider(str(tmp_path))



def test_no_redirect_handler_blocks_redirects():
    from training.local_video_providers import _NoRedirectHandler

    handler = _NoRedirectHandler()
    assert handler.redirect_request(
        None, None, 302, "Found", {}, "http://example.com/steal"
    ) is None


def test_whisper_provider_transcribes_timestamped_segments(monkeypatch, tmp_path):
    import sys
    import types

    class FakeSegment:
        start = 1.25
        end = 2.75
        text = "  Hello ARIA. "

    class FakeModel:
        def __init__(self, model, device, compute_type):
            assert model == str(model_dir.resolve())
            assert device == "cpu"
            assert compute_type == "int8"

        def transcribe(self, path, **kwargs):
            assert kwargs["language"] == "en"
            assert kwargs["vad_filter"] is True
            return iter([FakeSegment()]), object()

    fake_module = types.SimpleNamespace(WhisperModel=FakeModel)
    monkeypatch.setitem(sys.modules, "faster_whisper", fake_module)
    model_dir = tmp_path / "whisper"
    model_dir.mkdir()
    (model_dir / "model.bin").write_bytes(b"weights")
    provider = FasterWhisperSpeechProvider(str(model_dir))
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"video")
    result = provider.transcribe(video, language="en")
    assert result == [{"start_ms": 1250, "end_ms": 2750, "text": "Hello ARIA."}]
