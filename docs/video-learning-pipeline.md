# ARIA video-learning pipeline: implementation milestones

## Existing transcript intake

The repository has a timestamp-preserving SRT/WebVTT caption parser at
`training/video_transcript_ingest.py`. JSONL output retains source ID, source
URL, caption language, cue timestamps, and text. Records are marked
`review_status=pending` and `approved_for_training=false`.

## Added local video preprocessing

`aria/agent_video.py` adds a bounded local-media intake adapter:

- accepts supported local video files from a configured workspace;
- checks file size, duration, dimensions, and stream metadata using ffprobe;
- extracts a bounded number of timestamped JPEG frames using ffmpeg;
- extracts a mono PCM WAV track for the optional local transcription adapter;
- exposes `video.probe`, `video.extract_frames`, and `video.extract_audio` as workspace-tier tools;
- runs subprocesses with fixed argument arrays, no shell, and time limits.

This is media preprocessing, **not semantic video understanding**. The new\n`aria/agent_video_analysis.py` module defines a provider-neutral event schema\nthat requires timestamped visual/transcript evidence, but it does not supply\na model that can interpret those inputs. The adapter
does not fetch remote URLs, interpret frames, or train ARIA. Speech transcription is not bundled: a separate adapter can call an explicitly injected trusted local provider.
FFmpeg and ffprobe must be installed by the user and explicitly configured by
the trusted application.

## What remains

1. Integrate a vetted local speech-recognition provider that returns timestamped transcript segments; the current adapter only accepts a provider callable and does not guarantee timestamped segments.
2. Connect extracted frames and audio segments to a capable trained vision/audio
   model through a pluggable analyzer interface.
3. Produce timestamp-grounded summaries, event descriptions, and answers with
   uncertainty.
4. Evaluate against a small rights-cleared benchmark and independent human
   review.
5. Integrate into the Agent client only after privacy, resource, and quality gates.

## Rights and privacy

A public video URL is not permission to download, copy captions, or train.
Process only user-owned, licensed, or otherwise authorized media. Do not bypass
access controls or platform restrictions. Keep provenance and timestamps with
derived material. Do not silently upload user media to third parties or change
model weights from unreviewed uploads.

## Completion criteria

ARIA may be described as analyzing a video only after a supported end-to-end
pipeline actually runs and produces timestamp-grounded answers that pass
independent evaluation. Until then, this is a local preprocessing capability,
not a working video-understanding model.


## Local WAV transcription adapter

The Agent Mode branch includes `aria/agent_audio.py`. It validates workspace-relative WAV files before passing them to an explicitly injected trusted transcription callable. Accepted audio is mono, 16-bit uncompressed PCM at 16 kHz, 24 kHz, or 48 kHz; file size and duration are bounded. If no provider is configured, the tool reports `provider_not_configured` and returns no transcript. No network provider or speech model is bundled. The current callable contract returns plain text, not timestamped segments.

The adapter is preprocessing/integration infrastructure, not a speech-recognition model. A production integration still needs a vetted local ASR provider, consent and provenance handling, transcript quality checks, and tests on supported platforms.


## Blender-first analysis contract

The first domain-specific target is documented in
[`docs/blender-video-understanding.md`](blender-video-understanding.md).
It defines a Blender event vocabulary, cross-modal alignment, evidence-backed
operation ledger, timestamp-grounded question answering, and a staged
evaluation plan. The current `aria/agent_video_analysis.py` implementation
validates a trusted provider's structured observations; it does not itself
recognize Blender UI, OCR values, node graphs, shortcuts, or animations.
