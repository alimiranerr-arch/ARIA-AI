import base64
import json

from training.local_vision_lesson_adapter import LocalVisionLessonAdapter
from training.video_learning_pipeline import analyze_video_assets


def test_video_pipeline_sends_extracted_frame_pixels_to_local_vision_model(
    tmp_path, monkeypatch
):
    frame = tmp_path / "frame_0001.jpg"
    frame_bytes = b"\xff\xd8\xff" + b"test-frame-pixels"
    frame.write_bytes(frame_bytes)
    source_hash = "a" * 64
    media_assets = {
        "source_sha256": source_hash,
        "frames": [str(frame)],
        "sampling_mode": "uniform",
        "frame_interval_seconds": 10,
    }
    transcription = {
        "segments": [
            {"start_ms": 0, "end_ms": 1500, "text": "Create a variable."}
        ],
        "approved_for_training": False,
        "review_status": "pending",
    }
    model_result = {
        "title": "Variables",
        "summary": "A draft explaining a variable declaration.",
        "claims": [
            {
                "statement": "The lesson introduces a variable.",
                "evidence_ids": ["e000000", "e000001"],
            }
        ],
    }

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, size=-1):
            return json.dumps(model_result).encode("utf-8")[:size]

    class FakeOpener:
        def open(self, request, timeout):
            self.request = request
            self.timeout = timeout
            return FakeResponse()

    fake_opener = FakeOpener()
    monkeypatch.setattr(
        "training.local_vision_lesson_adapter.build_opener",
        lambda handler: fake_opener,
    )
    adapter = LocalVisionLessonAdapter("http://127.0.0.1:8765/analyze")

    result = analyze_video_assets(
        media_assets,
        source_sha256=source_hash,
        transcription=transcription,
        analyzer=adapter,
    )

    sent_payload = json.loads(fake_opener.request.data.decode("utf-8"))
    sent_frame = sent_payload["evidence"][0]
    assert sent_frame["kind"] == "image"
    assert base64.b64decode(sent_frame["image_base64"]) == frame_bytes
    assert sent_frame["evidence_id"] == "e000000"
    assert sent_payload["evidence"][1]["transcript_text"] == "Create a variable."
    assert result["pipeline_status"] == "draft_pending_review"
    assert result["analysis"]["lesson"]["title"] == "Variables"
    assert result["review_status"] == "pending"
    assert result["training_approval"] == "not_approved"
