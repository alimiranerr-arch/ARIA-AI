# ARIA video-learning pipeline: first implementation milestone

## Preserved programming sources

The 15 unique user-provided YouTube references cover 15 programming languages.
Swift was repeated in the user's message and is stored once. They are stored in `data/programming_video_sources.json`. The catalogue
preserves the exact submitted URLs. It is a reference list, not evidence that
videos have been watched, reviewed, or learned.

## What exists now

- A timestamp-preserving SRT/WebVTT caption parser:
  `training/video_transcript_ingest.py`.
- JSONL output retains source ID, source URL, caption language, cue timestamps,
  and text.
- Every generated record is explicitly marked `review_status=pending` and
  `approved_for_training=false`.
- Unit tests cover parsing, timestamps, malformed time order, and the review
  gate.

Run it only with a caption file you are permitted to use:

```bash
python -m training.video_transcript_ingest --input captions.vtt --output data/review/video.jsonl --source-id python-intro --source-url "https://youtu.be/VIDEO_ID" --language en
```

## What does not exist yet

This first milestone does not fetch YouTube videos or subtitles, decode video
frames, transcribe audio, call a capable ARIA reasoning model, generate
independent lessons, execute generated code, or train model weights. The
current ARIA Transformer is randomly initialized and cannot autonomously
understand these lessons.

## Next engineering milestones

1. Add a permission-aware media intake contract and local video metadata checks.
2. Add optional frame extraction with timestamps using a locally installed,
   supported media decoder; test it on short user-owned clips.
3. Add an audio/transcription adapter that emits timestamped text and records
   model/version provenance.
4. Implement a pluggable lesson-analyzer interface. It must return concepts,
   explanations, examples, exercises, and uncertainty, all linked to source
   timestamps. Do not label output as learned knowledge.
5. Add isolated, resource-limited code execution for generated examples.
6. Add held-out tests per language and require human review before any dataset
   approval or model training.

## Rights, privacy, and safety gates

- A public YouTube URL is not permission to download, copy captions, or train.
- Do not bypass access controls, paywalls, or platform restrictions.
- Only process user-owned, licensed, or otherwise authorized media/captions.
- Keep source provenance and timestamps attached to every derived record.
- Never execute generated code on the host with unrestricted permissions.
- Never silently change model weights from unreviewed uploads.

## Completion criteria

ARIA may be described as analyzing a video only after a supported end-to-end
pipeline actually runs. It may be described as learning a programming concept
only after its generated explanation and code pass independent held-out tests.


## Integrated local media pipeline bridge

A separate integration module now connects the existing media intake,
optional timestamped offline transcription, timeline alignment, and analyzer
contract through `training.video_learning_pipeline.analyze_video_assets`.

The bridge verifies source-hash consistency, converts transcript milliseconds
to seconds, associates frame references with timestamps, and rejects scene-mode
data unless every extracted frame has exactly one timestamp. Transcription
must remain explicitly unapproved for training.

This is orchestration only. Without an injected analyzer adapter, the result
stays `not_configured`. A real adapter must load frame pixels with its
configured vision-language runtime and cite supplied evidence IDs. No bundled
visual model, lesson understanding, or model training is added by this bridge.


## Local vision frame adapter

`training.local_vision_lesson_adapter.LocalVisionLessonAdapter` is an opt-in
bridge for a vision-language model service already running on the same machine.
Set `ARIA_VISION_MODEL_URL=http://127.0.0.1:8765/analyze` (adjust to the
local service's actual port and route), construct the adapter, and pass it to
`analyze_video_assets(..., analyzer=adapter)`.

Unlike a transcript/reference-only adapter, this bridge reads actual local
extracted frame files and sends their image bytes as base64 alongside timestamped
transcript evidence. It accepts JPEG, PNG, and WebP signatures; limits each
frame to 2 MB, each request to 24 frames / 32 MB of image data, the full JSON
request to 40 MB, and model responses to 1 MB. It permits only HTTP loopback
endpoints and rejects redirects.

The model service is not included or started by ARIA. No model weights are
downloaded. Unit tests use a fake local HTTP response and verify that frame
pixels are included; they do not prove real visual inference. The analyzer
contract still validates evidence IDs and leaves lesson drafts pending review
and unapproved for training.


## Native local Ollama vision runtime

For an existing local Ollama installation, ARIA now includes
`training.ollama_vision_lesson_adapter.OllamaVisionLessonAdapter`. It uses
Ollama's local `/api/chat` endpoint and sends extracted frame bytes in the
`images` field, with timestamped transcript and evidence-ID mapping in the
message content.

Example:

```python
from training.ollama_vision_lesson_adapter import OllamaVisionLessonAdapter
from training.video_learning_pipeline import analyze_video_assets

vision = OllamaVisionLessonAdapter(
    model="YOUR_INSTALLED_VISION_MODEL",
    endpoint="http://127.0.0.1:11434",
)
result = analyze_video_assets(
    media_assets,
    source_sha256=source_sha256,
    transcription=transcription,
    analyzer=vision,
)
```

Replace the model placeholder with the exact vision-capable model tag already
installed in Ollama. The adapter does not pull models or start Ollama. It only
accepts a loopback HTTP origin, disables proxies and redirects, and enforces
frame, evidence-count (512), total transcript (500,000 characters), finite/non-negative
timestamp, request, response, and timeout limits. The mock-based tests verify the
Ollama request shape and image-byte transfer, not compatibility with every
vision model or actual lesson understanding. Run the test suite locally and
perform a short, authorized sample-video inference before treating this as
operational.
