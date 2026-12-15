# ARIA Video Learning — ingestion design

## Current state
The first course is registered in `video_curriculum.json`. Its public YouTube metadata and topic timestamps have been checked. The video itself has **not** been downloaded, watched end-to-end, or ingested by the ARIA runtime. Registration is not the same as training.

## Processing pipeline
1. **Source validation** — confirm title, creator, language, duration, public availability, and usage rights.
2. **Audio understanding** — process permitted audio input; extract speech features and produce timestamped speech-to-text for verification. Keep speaker/audio features separate from the transcript.
3. **Visual understanding** — sample frames at bounded intervals and around scene changes; describe editor panels, diagrams, code, and demonstrations.
4. **Cross-modal alignment** — align spoken explanation, on-screen code, and timestamps; flag disagreements rather than guessing.
5. **Lesson synthesis** — create concise original notes, independently written examples, glossary, and practice questions. Do not copy the full transcript or redistribute the video.
6. **Verification** — run safe code examples in an isolated, resource-limited environment; ask new questions and use unseen exercises to measure mastery.
7. **Knowledge registration** — save provenance, topic coverage, confidence, errors, and review status. A lesson is not complete merely because a video was processed.

## Safety and reliability
- Never execute code copied from a video automatically on the host machine.
- Run examples only in a restricted sandbox with network access disabled by default.
- Keep original source URLs and timestamps for provenance.
- Do not treat captions alone as proof of visual understanding.
- Do not automatically modify model weights. Any future training must be a separate reviewed pipeline with datasets, evaluation, rollback, and explicit approval.
- Respect creator rights and platform terms; store ARIA-generated notes rather than full copyrighted transcripts or video files.

## First course
Python Full Course for free — Bro Code — `https://www.youtube.com/watch?v=ix9cRaBkVe0`

Initial lesson: Python output, variables, and input. The lesson is queued, not yet ingested. The next implementation step is a permitted media adapter and a testable audio/video alignment interface.

## Implemented alignment gate

`training/video_audio_alignment.py` now joins timestamped audio transcript
records with timestamped visual-description records from the same source. It
requires both inputs to have reviewed provenance and an explicit approval
decision, applies a bounded timestamp tolerance, and preserves audio-only
segments when no matching visual description exists. It does not generate
transcripts, inspect pixels, or claim visual understanding by itself.

The speech-to-text adapter still normalizes externally generated transcripts;
a real STT engine and a real image-understanding model have not yet been
connected to this pipeline. The current frame extractor only samples authorized
local media using ffmpeg. Metadata verification, caption ingestion, frame
extraction, and timestamp alignment are separate states and must not be
reported as end-to-end video learning.
