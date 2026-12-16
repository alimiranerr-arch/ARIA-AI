# ARIA video-learning pipeline: first implementation milestone

## Preserved programming sources

The catalog preserves the 15 unique YouTube references originally supplied by the user. The first curriculum stage now adds six separately curated public references: four JavaScript videos and four Python videos total, including the two original user-provided references. Curated metadata is checked against the public video descriptions; this is not a record of watching or learning.

The first stage is stored in `data/learning_stages/stage_001.json`. It contains exactly two languages and four video references per language. Every video remains `not_started`; transcript and analysis states remain pending. A catalog entry is not evidence that a video has been watched, reviewed, or learned.

## What exists now

- A timestamp-preserving SRT/WebVTT caption parser: `training/video_transcript_ingest.py`.
- JSONL output retains source ID, source URL, caption language, cue timestamps, and text.
- Every generated record is explicitly marked `review_status=pending` and `approved_for_training=false`.
- A two-language/four-video stage ledger tracks viewing, transcript, analysis, understanding score, and evidence.
- Unit tests verify that the real first-stage catalog contains four source URLs per language without marking any as watched.

Run the caption parser only with a caption file you are permitted to use:

```bash
python -m training.video_transcript_ingest --input captions.vtt --output data/review/video.jsonl --source-id python-intro --source-url "https://youtu.be/VIDEO_ID" --language en
```

## What does not exist yet

This milestone does not fetch YouTube videos or subtitles, decode video frames, transcribe audio, call a capable ARIA reasoning model, generate independent lessons, execute generated code, or train model weights. The current ARIA Transformer is randomly initialized and cannot autonomously understand these lessons.

## Next engineering milestones

1. Add a permission-aware media intake contract and local video metadata checks.
2. Add optional frame extraction with timestamps using a locally installed, supported media decoder; test it on short user-owned clips.
3. Add an audio/transcription adapter that emits timestamped text and records model/version provenance.
4. Implement a pluggable lesson-analyzer interface. It must return concepts, explanations, examples, exercises, and uncertainty, all linked to source timestamps. Do not label output as learned knowledge.
5. Add isolated, resource-limited code execution for generated examples.
6. Add held-out tests per language and require human review before any dataset approval or model training.

## Rights, privacy, and safety gates

- A public YouTube URL is not permission to download, copy captions, or train.
- Do not bypass access controls, paywalls, or platform restrictions.
- Only process user-owned, licensed, or otherwise authorized media/captions.
- Keep source provenance and timestamps attached to every derived record.
- Never execute generated code on the host with unrestricted permissions.
- Never silently change model weights from unreviewed uploads.

## Completion criteria

ARIA may be described as analyzing a video only after a supported end-to-end pipeline actually runs. It may be described as learning a programming concept only after its generated explanation and code pass independent held-out tests.
