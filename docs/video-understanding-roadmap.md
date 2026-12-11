# ARIA multimodal video-understanding roadmap

## Goal

Build toward genuine video understanding: ARIA should analyze visual content over time and relate it to audio and language, rather than treating a video as only a transcript or a pile of unrelated screenshots.

This document records an architecture target. It does **not** claim that video understanding is implemented.

## Current verified baseline

- The repository has a small, randomly initialized text Transformer prototype.
- The vision path is a randomly initialized image-patch encoder prototype with experimental image-text fusion.
- There is no trained visual model, video frame pipeline, audio encoder, audiovisual fusion model, or multimodal training/evaluation loop.
- Therefore the current ARIA model cannot yet reliably understand images, video, speech, motion, or design principles.

## Target pipeline

1. **Ingestion and safety**
   - Accept a user-provided video or an authorized source URL.
   - Check file type, duration, size, provenance, and usage rights.
   - Keep uploaded media local or in explicitly configured storage; do not silently upload it to third parties.
2. **Temporal visual analysis**
   - Decode video into timestamped frames and short clips.
   - Sample frames adaptively so important scene changes are not missed.
   - Use a trained vision/video encoder to represent objects, layout, text, actions, and changes over time.
3. **Audio analysis**
   - Extract an audio track when present.
   - Use speech recognition for a transcript and audio models for non-speech events when needed.
   - Preserve timestamps so speech and visual events can be aligned.
4. **Cross-modal reasoning**
   - Align frame/clip features, audio features, timestamps, and text.
   - Pass the aligned representations to a trained multimodal reasoning model.
   - Return conclusions with timestamps and uncertainty, not unsupported guesses.
5. **Evaluation**
   - Test scene description, temporal ordering, action/change recognition, audio-visual grounding, on-screen text, and question answering.
   - Include design-review tasks: spacing, alignment, contrast, typography, hierarchy, responsive behavior, and explanations grounded in visible evidence.
   - Keep held-out videos separate from training data and record source/license metadata.

## Resource-conscious execution

- Do not download a huge video corpus or the full Wikipedia dump to a personal computer or Git repository.
- Store a reviewed source catalogue and metadata separately from media files.
- Start with a small, permission-cleared benchmark and short clips; stream or process one clip at a time.
- Cache derived features only when storage, retention, and source terms allow it.
- Use a compatible pretrained model for experiments where its license and terms permit; otherwise plan for training data and compute before implementation.
- GitHub Actions should run code and unit tests, not large-scale model training.

## Implementation stages

- [ ] Define media input contract, limits, and privacy/retention behavior.
- [ ] Add timestamped frame extraction and deterministic tests.
- [ ] Add audio extraction/transcription adapter with timestamps.
- [ ] Select and document compatible pretrained vision/video and audio models.
- [ ] Build temporal and cross-modal fusion behind a modular interface.
- [ ] Add a small licensed evaluation set and measurable baseline.
- [ ] Train or fine-tune only after dataset rights, compute, and evaluation are reviewed.
- [ ] Integrate into the ARIA client/API only after quality and security checks.

## Non-goals for the first milestone

- Claiming human-like understanding.
- Training on arbitrary YouTube or copyrighted videos without permission.
- Downloading a massive corpus to the user's computer.
- Automatically learning from every uploaded video or changing model weights without review.

## Completion criteria

The feature is implemented only when the pipeline runs end-to-end on supported clips, produces timestamp-grounded answers, passes automated tests, and has documented evaluation results. Until then, this is a roadmap, not a working capability.
