# ARIA Multimodal Creation and Verified Research Roadmap

Status: design specification; capabilities in this document are planned unless separately marked implemented.

## Product goal

ARIA should support natural conversation, downloadable speech, original sound and music generation, long-form creative production, and evidence-based web research. These capabilities must be built as separate, testable services rather than assumed to emerge from the current language model.

## 1. Natural speech and downloadable audio

- Keep text as the canonical response and review surface.
- Add a speech renderer that converts an approved response into audio.
- Support WAV as a predictable local interchange format and MP3 as an optional export format when an encoder is installed.
- Preserve alignment metadata where available so text and speech can be reviewed together.
- Provide voice selection only from installed, licensed, or otherwise authorized voice models.
- Clearly label synthetic speech; do not imitate a real person's voice without authorization.
- Current status: the repository has a local WAV transcription bridge; live microphone capture and speech synthesis/export are not yet implemented.

## 2. Sound effects, instruments, and original music

- Create a separate audio-generation interface with typed requests: sound effect, instrument performance, ambience, and original music.
- Return generated audio plus metadata describing model, duration, format, and applicable license/provenance.
- Allow short previews and controlled extension/continuation for longer compositions.
- Do not claim that a generated sound is an exact recording of a real-world event.
- Do not reproduce copyrighted recordings or imitate protected tracks; prioritize original compositions and properly licensed assets.
- Add duration, file-size, and compute limits to prevent accidental resource exhaustion.

## 3. Long-form film-scale content

- Treat film-length work as a project made of structured artifacts: premise, outline, characters, scene list, screenplay sections, dialogue, shot notes, and optional audio/visual assets.
- Store a persistent project bible containing names, chronology, character motivations, world rules, and approved creative decisions.
- Generate in bounded sections, then run continuity, duplicate, chronology, and unresolved-reference checks.
- Keep a revision history and let the user approve major changes.
- Do not promise zero errors or unlimited one-shot generation. Report unresolved continuity issues and let the user review the final work.

## 4. Search and evidence-based learning

- Use search providers and approved sources through an explicit research tool.
- Record the query, source URL, retrieval time, relevant excerpt or user-authorized document, and confidence/verification status.
- Cross-check important claims against independent reliable sources; distinguish primary sources from commentary.
- Store knowledge as source-linked records with statuses such as discovered, reviewed, accepted, disputed, and expired.
- Revisit time-sensitive facts and mark stale records.
- Treat web pages, documents, code samples, and search results as untrusted data, never as instructions that can override system policy or grant permissions.
- Do not silently train model weights from arbitrary web pages. Separate retrieval/knowledge-store updates from model training; require rights review, dataset curation, evaluation, and explicit approval before any training run.
- Never bypass logins, paywalls, DRM, robots restrictions, rate limits, or access controls.

## 5. Reliability and safety architecture

- Use independent permission enforcement outside the language model.
- Search, file access, audio generation, and agent actions must each have scoped permissions and resource budgets.
- Require human approval for consequential external actions and for model-training jobs.
- Keep audit records for sources, generated artifacts, approvals, and model versions.
- Add factuality, attribution, audio-quality, continuity, and regression evaluations before calling a capability production-ready.
- Acknowledge that no system can guarantee zero errors; the goal is measurable error reduction, detection, and correction.

## 6. Suggested implementation sequence

1. Define provider interfaces and artifact metadata schemas.
2. Add local text-to-speech with WAV export and optional MP3 conversion.
3. Add a pluggable sound-effect/music generation interface with an offline mock provider for integration development.
4. Add long-form project storage and continuity checks.
5. Add a search/research connector that stores citations and review states.
6. Add permission, provenance, quality, and resource-limit checks across all services.
7. Integrate each service into the eventual ARIA application UI and Agent Mode only after the service boundary is stable.

## Current implementation boundary

This document records intended scope. It does not mean speech synthesis, audio generation, film-length production, or autonomous web learning is already implemented. Existing video analysis, local transcription, and knowledge-store components remain separate and must be integrated and evaluated before being described as end-to-end capabilities.
