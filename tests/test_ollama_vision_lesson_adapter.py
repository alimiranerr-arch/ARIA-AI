import base64
import json
from pathlib import Path

import pytest

from training.local_vision_lesson_adapter import LocalVisionAdapterError
from training.ollama_vision_lesson_adapter import OllamaVisionLessonAdapter


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, size=-1):
        return self.payload[:size]


class FakeOpener:
    def __init__(self, response):
        self.response = response

    def open(self, request, timeout):
        self.request = request
        self.timeout = timeout
        return self.response


def test_ollama_adapter_sends_frame_pixels_and_parses_lesson_json(tmp_path):
    frame = tmp_path / "frame.jpg"
    image_bytes = b"\xff\xd8\xff" + b"ollama-test-image"
    frame.write_bytes(image_bytes)
    lesson = {
        "title": "Variables",
        "summary": "A short draft.",
        "claims": [{"statement": "A variable is introduced.",
                    "evidence_ids": ["e000000", "e000001"]}],
    }
    envelope = {"message": {"content": json.dumps(lesson)}}
    opener = FakeOpener(FakeResponse(json.dumps(envelope).encode("utf-8")))
    adapter = OllamaVisionLessonAdapter("vision-model", opener=opener)

    result = adapter.analyze([
        {"evidence_id": "e000000", "timestamp_seconds": 0,
         "kind": "frame_reference", "reference": str(frame)},
        {"evidence_id": "e000001", "timestamp_seconds": 1,
         "kind": "transcript", "transcript_text": "Create a variable."},
    ])

    payload = json.loads(opener.request.data.decode("utf-8"))
    assert opener.request.full_url == "http://127.0.0.1:11434/api/chat"
    assert payload["model"] == "vision-model"
    assert base64.b64decode(payload["messages"][0]["images"][0]) == image_bytes
    assert "e000001" in payload["messages"][0]["content"]
    assert "Create a variable." in payload["messages"][0]["content"]
    assert result == lesson


def test_ollama_adapter_rejects_remote_endpoint():
    with pytest.raises(LocalVisionAdapterError, match="loopback"):
        OllamaVisionLessonAdapter(
            "vision-model", endpoint="http://example.com:11434"
        )


def test_ollama_adapter_requires_model_name():
    with pytest.raises(LocalVisionAdapterError, match="model name"):
        OllamaVisionLessonAdapter(" ")



@pytest.mark.parametrize("timestamp", [-0.1, float("nan"), float("inf"), 10**1000])
def test_ollama_adapter_rejects_invalid_timestamps(tmp_path, timestamp):
    frame = tmp_path / "frame.jpg"
    frame.write_bytes(b"\\xff\\xd8\\xff" + b"image")
    adapter = OllamaVisionLessonAdapter("vision-model", opener=FakeOpener(FakeResponse(b"{}")))
    with pytest.raises(LocalVisionAdapterError, match="timestamp"):
        adapter.analyze([
            {"evidence_id": "e000000", "timestamp_seconds": timestamp,
             "kind": "frame_reference", "reference": str(frame)}
        ])


def test_ollama_adapter_bounds_evidence_count():
    adapter = OllamaVisionLessonAdapter("vision-model", opener=FakeOpener(FakeResponse(b"{}")))
    evidence = [
        {"evidence_id": f"e{i}", "timestamp_seconds": i,
         "kind": "transcript", "transcript_text": "x"}
        for i in range(513)
    ]
    with pytest.raises(LocalVisionAdapterError, match="evidence items"):
        adapter.analyze(evidence)


def test_ollama_adapter_bounds_total_transcript_size():
    adapter = OllamaVisionLessonAdapter("vision-model", opener=FakeOpener(FakeResponse(b"{}")))
    evidence = [
        {"evidence_id": "e000000", "timestamp_seconds": 0,
         "kind": "transcript", "transcript_text": "x" * 500_001}
    ]
    with pytest.raises(LocalVisionAdapterError, match="transcript text"):
        adapter.analyze(evidence)
