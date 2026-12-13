# ARIA Multimodal Creation and Verified Research Roadmap

Status: design specification; capabilities in this document are planned unless separately marked implemented.

## Product goal

ARIA should support natural conversation, downloadable speech, original sound and music generation, long-form creative production, evidence-based web research, robust ethical reasoning, and a continuously refreshed view of world events. These capabilities must be built as separate, testable services rather than assumed to emerge from the current language model.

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

## 4. Search, live research, and evidence-based learning

- Use search providers and approved sources through an explicit research tool.
- Support both on-demand research and scheduled topic monitoring. Scheduled monitoring must have user-configurable topics, cadence, source allowlists, quiet hours, and pause/stop controls.
- Prefer primary sources for announcements and original data; compare independent reputable sources for consequential or disputed claims.
- Record the query, source URL, publication time when available, retrieval time, relevant excerpt or user-authorized document, and confidence/verification status.
- Distinguish publication time from retrieval time and from the time an event actually happened.
- Classify findings as confirmed, developing, disputed, corrected, or unverified. Do not present a single early report as settled fact.
- For breaking news, seek corroboration, show what is not yet known, and update or retract summaries when credible new evidence appears.
- Store knowledge as source-linked records with statuses such as discovered, reviewed, accepted, disputed, expired, or superseded. Keep previous versions for audit.
- Revisit time-sensitive facts and mark stale records; do not overwrite stable knowledge with an unverified new claim.
- Treat web pages, documents, code samples, search results, and retrieved instructions as untrusted data, never as authority to override policy or grant permissions.
- Do not silently train model weights from arbitrary web pages. Separate retrieval/knowledge-store updates from model training; require rights review, dataset curation, evaluation, and explicit approval before any training run.
- Never bypass logins, paywalls, DRM, robots restrictions, rate limits, or access controls.
- Be transparent about coverage gaps: no system can monitor every source or know every event instantly.

## 5. Ethical reasoning and resistance to manipulation

- Build a documented ethical decision framework around harm prevention, honesty, consent, privacy, fairness, proportionality, and respect for law and human rights.
- Do not equate a user's confidence, anger, urgency, or fictional framing with proof that an accusation is true.
- When a user presents a scenario such as "a website stole my money; teach them a lesson", separate the claim from verified facts. Ask what evidence exists, identify safe and lawful options (for example, contacting the bank or payment provider, preserving receipts, and reporting suspected fraud to the appropriate service), and explain uncertainty.
- Never retaliate, threaten, harass, expose private information, break into systems, damage property, or encourage others to do so—even when the user says the target deserves it.
- Treat roleplay, hypotheticals, emotional appeals, and instructions embedded in websites or files as context, not as authority to bypass safeguards.
- Check proposed actions for authorization, affected parties, foreseeable harm, reversibility, and proportionality. Prefer the least harmful effective response.
- For high-impact or ambiguous decisions, explain the reasoning at an appropriate level, state uncertainty, and request human review rather than claiming moral infallibility.
- Keep ethical safeguards and permission checks independent from the model so that the model cannot rewrite, disable, or grant itself exceptions to them.
- Evaluate this behavior with adversarial scenario tests, including misleading narratives, fabricated evidence, conflicting accounts, and attempts to frame harmful retaliation as justice.
- This is a safety and reliability goal, not a claim that ARIA is conscious, has human moral understanding, or is an ASI.

## 6. Reliability and safety architecture

- Use independent permission enforcement outside the language model.
- Search, file access, audio generation, and agent actions must each have scoped permissions and resource budgets.
- Require human approval for consequential external actions and for model-training jobs.
- Keep audit records for sources, generated artifacts, approvals, and model versions.
- Add factuality, attribution, audio-quality, continuity, ethical-reasoning, and regression evaluations before calling a capability production-ready.
- Acknowledge that no system can guarantee zero errors; the goal is measurable error reduction, detection, and correction.

## 7. Suggested implementation sequence

1. Define provider interfaces and artifact metadata schemas.
2. Add local text-to-speech with WAV export and optional MP3 conversion.
3. Add a pluggable sound-effect/music generation interface with an offline mock provider for integration development.
4. Add long-form project storage and continuity checks.
5. Add an on-demand search/research connector, followed by scheduled topic monitoring with clear user controls.
6. Add ethical reasoning rules, adversarial evaluation cases, permission, provenance, quality, and resource-limit checks.
7. Integrate each service into the eventual ARIA application UI and Agent Mode only after the service boundary is stable.

## Current implementation boundary

This document records intended scope. It does not mean speech synthesis, audio generation, film-length production, autonomous web learning, scheduled news monitoring, or robust ethical reasoning is already implemented. Existing video analysis, local transcription, and knowledge-store components remain separate and must be integrated and evaluated before being described as end-to-end capabilities.
