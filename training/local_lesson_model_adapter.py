"""Optional adapter for a model server running on the same machine.

The adapter is deliberately disabled unless ARIA_LESSON_MODEL_URL is configured.
Only loopback HTTP endpoints are accepted; model output remains an untrusted draft
and is validated by training.multimodal_lesson_analyzer.
"""
from __future__ import annotations

import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener


class _RejectRedirects(HTTPRedirectHandler):
    """Prevent a loopback request from being redirected to another host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class LocalModelAdapterError(RuntimeError):
    """Raised when the configured local model service cannot be used."""


class LocalLessonModelAdapter:
    """Send traceable evidence to a loopback JSON model service."""

    def __init__(self, endpoint: str | None = None, timeout_seconds: float = 30.0):
        configured = endpoint if endpoint is not None else os.getenv("ARIA_LESSON_MODEL_URL", "")
        if not configured.strip():
            raise LocalModelAdapterError(
                "No local lesson model configured; set ARIA_LESSON_MODEL_URL."
            )
        parsed = urlparse(configured)
        if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise LocalModelAdapterError(
                "Lesson model endpoint must use HTTP on localhost/loopback only."
            )
        if not parsed.path:
            raise LocalModelAdapterError("Lesson model endpoint must include an API path.")
        if timeout_seconds <= 0:
            raise LocalModelAdapterError("timeout_seconds must be positive.")
        self.endpoint = configured
        self.timeout_seconds = timeout_seconds

    def analyze(self, evidence: list[dict]) -> dict:
        payload = json.dumps(
            {
                "task": "analyze_lesson_evidence",
                "output_schema": {
                    "title": "string",
                    "summary": "string",
                    "claims": [
                        {"statement": "string", "evidence_ids": ["known evidence ID"]}
                    ],
                },
                "evidence": evidence,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        request = Request(
            self.endpoint,
            data=payload,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        try:
            with build_opener(_RejectRedirects()).open(request, timeout=self.timeout_seconds) as response:
                raw = response.read(1_000_001)
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            raise LocalModelAdapterError(f"Local lesson model request failed: {exc}") from exc
        if len(raw) > 1_000_000:
            raise LocalModelAdapterError("Local lesson model response exceeded 1 MB.")
        try:
            result = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise LocalModelAdapterError("Local lesson model returned invalid JSON.") from exc
        if not isinstance(result, dict):
            raise LocalModelAdapterError("Local lesson model response must be a JSON object.")
        return result
