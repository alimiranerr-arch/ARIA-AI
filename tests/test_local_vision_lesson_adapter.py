import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from training.local_vision_lesson_adapter import (
    LocalVisionAdapterError,
    LocalVisionLessonAdapter,
)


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


class LocalVisionLessonAdapterTests(unittest.TestCase):
    def test_requires_explicit_loopback_configuration(self):
        with self.assertRaisesRegex(LocalVisionAdapterError, "No local vision model"):
            LocalVisionLessonAdapter("")
        with self.assertRaisesRegex(LocalVisionAdapterError, "localhost/loopback"):
            LocalVisionLessonAdapter("https://example.com/analyze")

    def test_sends_image_pixels_and_transcript_with_evidence_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            frame = Path(directory) / "frame.jpg"
            image_bytes = b"\xff\xd8\xff" + b"fake-jpeg-payload"
            frame.write_bytes(image_bytes)
            draft = {"title": "Variables", "summary": "Lesson draft.", "claims": []}
            fake = FakeOpener(FakeResponse(json.dumps(draft).encode()))
            evidence = [
                {"evidence_id": "e000000", "timestamp_seconds": 0.0,
                 "kind": "frame_reference", "reference": str(frame)},
                {"evidence_id": "e000001", "timestamp_seconds": 1.0,
                 "kind": "transcript", "reference": "transcript:0",
                 "transcript_text": "Create a variable."},
            ]
            with patch(
                "training.local_vision_lesson_adapter.build_opener",
                return_value=fake,
            ):
                result = LocalVisionLessonAdapter(
                    "http://127.0.0.1:8765/analyze"
                ).analyze(evidence)

            body = json.loads(fake.request.data.decode())
            image_item, speech_item = body["evidence"]
            self.assertEqual(result, draft)
            self.assertEqual(image_item["kind"], "image")
            self.assertEqual(base64.b64decode(image_item["image_base64"]), image_bytes)
            self.assertEqual(image_item["evidence_id"], "e000000")
            self.assertEqual(speech_item["transcript_text"], "Create a variable.")
            self.assertEqual(speech_item["evidence_id"], "e000001")
            self.assertEqual(fake.request.get_method(), "POST")

    def test_rejects_image_signature_mismatch(self):
        with tempfile.TemporaryDirectory() as directory:
            frame = Path(directory) / "frame.jpg"
            frame.write_bytes(b"not-an-image")
            evidence = [{"evidence_id": "e000000", "kind": "frame_reference",
                         "reference": str(frame)}]
            with self.assertRaisesRegex(LocalVisionAdapterError, "invalid image"):
                LocalVisionLessonAdapter(
                    "http://localhost:8765/analyze"
                )._prepare_evidence(evidence)

    def test_rejects_duplicate_evidence_ids(self):
        evidence = [
            {"evidence_id": "same", "kind": "transcript", "transcript_text": "one"},
            {"evidence_id": "same", "kind": "transcript", "transcript_text": "two"},
        ]
        with self.assertRaisesRegex(LocalVisionAdapterError, "unique"):
            LocalVisionLessonAdapter(
                "http://localhost:8765/analyze"
            )._prepare_evidence(evidence)

    def test_rejects_too_many_frames(self):
        evidence = [
            {"evidence_id": f"e{i}", "kind": "frame_reference", "reference": "x.jpg"}
            for i in range(25)
        ]
        adapter = LocalVisionLessonAdapter("http://localhost:8765/analyze")
        with self.assertRaisesRegex(LocalVisionAdapterError, "at most 24"):
            adapter._prepare_evidence(evidence)


if __name__ == "__main__":
    unittest.main()
