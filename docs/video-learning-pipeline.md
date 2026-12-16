# ARIA video-learning pipeline: first implementation milestones

## First curriculum stage

The first stage is stored in `data/learning_stages/stage_001.json`: exactly two languages (JavaScript and Python), four video references each. The source catalog preserves the 15 unique URLs originally supplied by the user and adds six separately curated public references so the first stage has four references per language. References are not evidence of watching or learning. Every stage-one record remains `not_started`.

## Implemented components

- `training/video_transcript_ingest.py`: parses user-provided SRT/WebVTT captions into timestamped JSONL.
- `training/programming_learning_ledger.py`: tracks two languages, four videos per language, review state, evidence, and professional assessment.
- `training/lesson_evidence.py`: builds a provenance-preserving analysis packet and validates proposed concepts, examples, and exercises against exact transcript quotes and timestamps. When caption cues are available, it preserves and checks their finer-grained timestamps rather than accepting any timestamp from the wider transcript chunk.
- Every ingested or validated record remains `review_status=pending` and `approved_for_training=false`.
- Unit tests cover timestamp preservation, source identity, review gates, and evidence quote validation.

Example caption ingestion (use only captions you are authorized to process):

```bash
python -m training.video_transcript_ingest --input captions.vtt --output data/review/video.jsonl --source-id python-intro --source-url "https://youtu.be/VIDEO_ID" --language en
```

## What is not implemented

The repository does not currently fetch YouTube videos or subtitles, decode video frames, transcribe audio, call a capable ARIA reasoning model, generate lessons autonomously, execute generated code, or train model weights. The new evidence module is a validator and packet builder; it is not an AI analyzer and does not itself understand a lesson.

## Next milestones

1. Add permission-aware local media intake and video metadata checks.
2. Add optional frame extraction with timestamps for authorized local clips.
3. Add a transcription adapter that records model/version provenance.
4. Connect a real lesson-analyzer adapter, then test its outputs against the evidence validator.
5. Add isolated, resource-limited code execution for generated examples.
6. Add held-out language tests and human review before dataset approval or model training.

## Rights, privacy, and safety

- A public YouTube URL is not permission to download, copy captions, or train.
- Do not bypass access controls, paywalls, or platform restrictions.
- Only process user-owned, licensed, or otherwise authorized media/captions.
- Keep provenance and timestamps attached to derived records.
- Never execute generated code on the host with unrestricted permissions.
- Never silently change model weights from unreviewed uploads.

## Completion criteria

ARIA may be described as analyzing a video only after a supported end-to-end pipeline actually runs. It may be described as learning a programming concept only after its generated explanation and code pass independent held-out tests.
