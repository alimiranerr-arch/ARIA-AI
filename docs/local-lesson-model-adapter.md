# Local lesson-model adapter

ARIA can optionally send timestamped transcript/frame evidence to a model service
running on the same computer. This is an adapter boundary, not a bundled AI model.

## Enable it

1. Start a compatible local JSON model service bound only to loopback.
2. Configure `ARIA_LESSON_MODEL_URL=http://127.0.0.1:8765/analyze` (use the
   actual local port and API path).
3. Construct `LocalLessonModelAdapter()` and pass it to
   `analyze_lesson(timeline, analyzer=...)` from
   `training.multimodal_lesson_analyzer`.

The service receives a JSON POST with task name, requested output shape, and the
evidence packet. It must return a JSON object with `title`, `summary`, and
`claims`; each claim must cite evidence IDs from the supplied packet.

## Safety and truthfulness

- No endpoint is configured by default. Without a local model service, ARIA must
  report `not_configured`.
- Only HTTP loopback endpoints (`localhost`, `127.0.0.1`, or `::1`) are accepted.
- Requests have a timeout; responses are limited to 1 MB.
- Model output is untrusted draft content. It must still pass the existing
  evidence-ID validator and remain pending human review.
- This adapter does not download or watch YouTube videos, extract transcripts,
  inspect frame pixels, train model weights, or prove that ARIA understands a
  programming language.
- The compatible local model server itself is not included in this repository.

## Verification

Unit tests mock the local HTTP response. They verify request shape, explicit
configuration, loopback-only endpoint validation, malformed JSON handling, and
response-size limits. These tests do not demonstrate real model inference.
