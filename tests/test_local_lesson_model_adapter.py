import json
import unittest
from unittest.mock import patch

from training.local_lesson_model_adapter import (
    LocalLessonModelAdapter,
    LocalModelAdapterError,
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


class LocalLessonModelAdapterTests(unittest.TestCase):
    def test_requires_explicit_configuration(self):
        with patch.dict("os.environ", {"ARIA_LESSON_MODEL_URL": ""}):
            with self.assertRaisesRegex(LocalModelAdapterError, "No local lesson model"):
                LocalLessonModelAdapter()

    def test_rejects_non_loopback_endpoint(self):
        with self.assertRaisesRegex(LocalModelAdapterError, "localhost/loopback"):
            LocalLessonModelAdapter("https://example.com/analyze")

    def test_sends_evidence_and_returns_structured_draft(self):
        draft = {
            "title": "Variables",
            "summary": "An introduction.",
            "claims": [{"statement": "Variables store values.", "evidence_ids": ["e000000"]}],
        }
        evidence = [{
            "evidence_id": "e000000",
            "timestamp_seconds": 2.0,
            "kind": "transcript",
            "reference": "transcript:0",
            "transcript_text": "A variable stores a value.",
        }]
        with patch(
            "training.local_lesson_model_adapter.build_opener",
            return_value=FakeOpener(FakeResponse(json.dumps(draft).encode("utf-8"))),
        ) as mocked:
            result = LocalLessonModelAdapter("http://127.0.0.1:8765/analyze").analyze(evidence)

        self.assertEqual(result, draft)
        request = mocked.return_value.request
        body = json.loads(request.data.decode("utf-8"))
        self.assertEqual(body["task"], "analyze_lesson_evidence")
        self.assertEqual(body["evidence"], evidence)
        self.assertEqual(request.get_method(), "POST")

    def test_redirects_are_disabled(self):
        from training.local_lesson_model_adapter import _RejectRedirects

        handler = _RejectRedirects()
        redirect = handler.redirect_request(
            None, None, 302, "Found", {}, "http://example.com/steal"
        )
        self.assertIsNone(redirect)

    def test_rejects_invalid_json_response(self):
        with patch(
            "training.local_lesson_model_adapter.build_opener",
            return_value=FakeOpener(FakeResponse(b"not-json")),
        ):
            with self.assertRaisesRegex(LocalModelAdapterError, "invalid JSON"):
                LocalLessonModelAdapter("http://localhost:8765/analyze").analyze([])

    def test_rejects_oversized_response(self):
        with patch(
            "training.local_lesson_model_adapter.build_opener",
            return_value=FakeOpener(FakeResponse(b"x" * 1_000_001)),
        ):
            with self.assertRaisesRegex(LocalModelAdapterError, "exceeded 1 MB"):
                LocalLessonModelAdapter("http://localhost:8765/analyze").analyze([])


if __name__ == "__main__":
    unittest.main()
