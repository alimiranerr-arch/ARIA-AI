# ARIA multimodal learning and training handoff

Status: local video analysis already combines sampled visual frames, optional OCR,
and optional local speech recognition. This change adds a standalone audio-to-
knowledge path and a guarded path from reviewed media records to the existing
text-model trainer. It does not claim that video/audio encoders are part of the
Transformer or that model weights have been updated.

## Video and audio intake

- `aria/agent_video_pipeline.py` already coordinates local video metadata,
  scene-aware frame extraction, optional local Faster-Whisper transcription,
  optional Tesseract OCR, and an injected local vision model. Analysis events
  cite frame, transcript, and OCR evidence and are stored as pending records.
- `training/audio_knowledge_ingest.py` adds
  `audio.ingest_learning_wav`. With a preconfigured local ASR provider, it
  transcribes a user-selected workspace WAV and stores timestamped transcript
  segments in the same `VideoKnowledgeStore` review queue.
- Audio ingestion is enabled in the local Agent runtime only when a local
  speech-model directory is configured. It does not download models, access a
  microphone, or send audio to a hosted service.
- Audio and video knowledge records start as `pending` and
  `approved_for_training=false`. They are retrieval/review records, not model
  training and not proof that a transcript is correct.

## Rights and quality gates

1. A human reviews the extracted content and accepts the knowledge record.
2. A separate human rights review records the license, permission basis,
   reviewer, date, and upstream-source review.
3. Only records accepted and explicitly rights-approved by
   `VideoKnowledgeStore` can be exported by
   `video.knowledge_export_training`.
4. `training/prepare_approved_media_dataset.py` rechecks the export metadata,
   groups records by source, and creates train/validation text files without
   splitting one source across both sets.
5. `training/train.py --media-manifest` verifies the prepared manifest and
   dataset hashes before training a media-derived dataset.

Public availability, a YouTube URL, a transcript, or a user-provided file does
not itself grant training rights. Do not bypass logins, paywalls, DRM, or
platform restrictions. Keep personal conversations and private recordings out
of training data unless there is a separately designed, explicit and lawful
permission process.

## Model capability boundary

The current ARIA model is a byte-level text Transformer. The media pipeline uses
external local vision and speech models to extract evidence and then produces
text learning candidates. It does not make ARIA's Transformer natively
multimodal. Native audio/video understanding would require a separately
designed and evaluated encoder/fusion architecture and suitable licensed
multimodal training data.

No model training was started by this implementation. Training still requires
a sufficiently large, diverse, rights-cleared dataset, compute, a held-out
evaluation set, and an explicit decision to run the training job. The
`--media-manifest` option adds a provenance/integrity check; it does not
guarantee dataset quality or model capability.
