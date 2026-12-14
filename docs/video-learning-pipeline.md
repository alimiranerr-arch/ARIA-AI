# ARIA video-learning pipeline: first implementation milestone

## Preserved programming sources

The 15 unique user-provided YouTube references cover 15 programming languages.
Swift was repeated in the user's message and is stored once. They are stored in `data/programming_video_sources.json`. The catalogue
preserves the exact submitted URLs. It is a reference list, not evidence that
videos have been watched, reviewed, or learned.

## What exists now

- A timestamp-preserving SRT/WebVTT caption parser:
  `training/video_transcript_ingest.py`.
- A bridge adapter, `training/video_learning_adapter.py`, converts authorized
  caption text into the shared learning-record schema and keeps each chunk's
  start/end timestamps attached to its pending review record.
- An audio transcript adapter, `training/audio_transcript_adapter.py`,
  normalizes timestamped output from an external speech-to-text engine and
  records engine/version provenance. It does not itself recognize speech.
- A bounded local frame sampler, `training/video_frame_extract.py`, uses an
  installed FFmpeg binary to extract a small number of timestamped JPEG frames.
  It applies input-size, duration, frame-count, frame-size, and timeout limits;
  rejects non-finite/Boolean timing values; refuses to overwrite existing
  frame files; and records a SHA-256 digest for each extracted frame.
- JSONL output retains source ID, source URL, caption language, cue timestamps,
  and text.
- Every generated record is explicitly marked `review_status=pending` and
  `approved_for_training=false`.
- Unit tests cover parsing, timestamps, malformed time order, the review
  gate, frame digests, invalid timing values, and overwrite protection.

Run it only with a caption file you are permitted to use:

```bash
python -m training.video_transcript_ingest --input captions.vtt --output data/review/video.jsonl --source-id python-intro --source-url "https://youtu.be/VIDEO_ID" --language en
```

## What does not exist yet

This first milestone does not fetch YouTube videos or subtitles, perform visual
understanding of extracted frames, transcribe audio, call a capable ARIA
reasoning model, generate independent lessons, execute generated code, or train
model weights. The
current ARIA Transformer is randomly initialized and cannot autonomously
understand these lessons.

## Next engineering milestones

1. Add a permission-aware media intake contract and local video metadata checks.
2. Connect extracted frames to a trained vision encoder and preserve visual
   evidence and timestamps in review records.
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
