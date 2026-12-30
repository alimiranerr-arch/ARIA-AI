# BattleZ0ne Voice Dataset Contract

Status: metadata validation foundation only. This does not ingest, inspect, synthesize, or train on audio.

## Purpose

BattleZ0ne voice recordings need traceable rights and consistent metadata before they can enter any future training or runtime pipeline. Each record identifies one audio asset, its language and speaker, technical properties, intended dataset split, content hash, and explicit permissions.

## Required metadata

- Stable asset, speaker, and fictional voice-profile identifiers.
- Relative path inside a managed dataset root; absolute paths and traversal segments are rejected.
- SHA-256 digest in hexadecimal form.
- BCP-47-like language tag such as `tr-TR` or `en-US`.
- Duration, sample rate, channel count, and audio format.
- One split: `train`, `validation`, or `test`.
- Explicit permission for both model training and commercial game use.
- A non-empty licence or consent-record identifier.

Supported container labels in this first contract: WAV, FLAC, and OGG. The validator does not decode files or prove that the declared format, duration, hash, or sample rate matches the bytes on disk. A later ingestion stage must perform those checks.

## Safety and rights rules

- No recording is eligible unless both training and commercial-use consent are explicitly true.
- Keep the applicable licence/consent reference with each record.
- Use original fictional character voices or recordings from speakers who have given informed permission for the stated uses.
- Do not clone or imitate an identifiable person without permission.
- Do not treat a voice actor's consent for one use as permission for unrelated uses.

## Current implementation boundary

`aria/battlezone_voice/dataset.py` validates in-memory manifest metadata and rejects duplicate asset IDs, duplicate paths, invalid hashes, unsafe paths, unsupported formats, invalid technical metadata, and missing consent.

It does **not**:
- read or hash audio files;
- verify consent documents or licence claims;
- normalize, denoise, segment, or transcribe recordings;
- synthesize speech or generate voice samples;
- train or fine-tune a model;
- claim that any language or voice is production-ready.

These checks are required before a real audio ingestion or training milestone can be declared.
