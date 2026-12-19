# BattleZ0ne Exclusive Emotional Multilingual Voice Engine

Status: architecture specification only. No speech model has been trained and no generated voice capability is claimed yet.

## Product goal

Build a dedicated voice system exclusively for BattleZ0ne. It is a separate module in the ARIA-AI development repository, but it is not a general-purpose ARIA voice feature and is not intended for DIGI-CAT or other projects. It synthesizes original character voices, expressive dialogue, short reactions, laughter, and radio-filtered speech. The long-term target is extremely large output variety (the user's target is 100,000,000 distinct outputs), not 100 million separately stored recordings.

The engine is BattleZ0ne-exclusive and separately packaged from ARIA's general assistant voice. It must not depend on a hosted speech-generation API. Training, inference, voice assets, and caching should be self-hostable. Frameworks and open research implementations may be used as development tools, but the production voice model and serving path should remain under the project's control.

## Core architecture

1. **Dialogue/event input**
   - Accept structured dialogue events from BattleZ0ne rather than only plain text.
   - Fields: character_id, language, text, emotion, intensity, delivery, context, radio_profile, and optional pronunciation hints.
   - Example emotions: neutral, confident, excited, surprised, worried, frustrated, sad, relieved, amused.
   - Example delivery: conversational, command, whisper, shout, breathless, calm, radio.
   - Emotion is expressive acting metadata, not a change to the meaning of the line.

2. **Character voice registry**
   - Stable original voice identity per character.
   - Store voice profile, language capability, pitch range, speaking rhythm, accent label, timbre descriptors, and supported emotion/delivery ranges.
   - Do not imitate identifiable real people or living/deceased public figures without permission. Prefer original fictional voices and properly licensed, consented recordings.

3. **Multilingual text front end**
   - Language detection only as a fallback; BattleZ0ne should pass an explicit language code.
   - Language-specific normalization, number/date reading, phonemization or grapheme-to-phoneme conversion, pronunciation dictionary, and punctuation handling.
   - Keep separate quality/coverage tests per language. Do not claim a language is supported until it passes native-speaker review.

4. **Expressive acoustic model**
   - Condition synthesis on voice identity, language, emotion, intensity, delivery, and speaking context.
   - Model prosody explicitly: pitch contour, pace, pauses, emphasis, energy, and voice texture.
   - Support laughter, chuckles, sighs, gasps, and short non-verbal reactions as dedicated events rather than relying on text-only spelling.
   - Avoid making every character sound equally dramatic; intensity must be controllable and subtle by default.

5. **Audio post-processing**
   - Optional radio band-limit, static/noise layer, compression, distance/room ambience, and channel simulation.
   - Effects must be separate from the clean source so dialogue can be mixed, subtitled, or replayed without radio processing.
   - Preserve intelligibility and provide a clean accessibility mix.

6. **Runtime and performance**
   - Local inference with model/device capability detection.
   - Pre-generate frequent lines and cache by a deterministic key (voice, language, text, emotion, intensity, delivery, effect profile, model version).
   - Generate uncommon lines on demand; stream audio chunks when latency permits.
   - Include fallback prerecorded lines for offline/low-resource devices.
   - Keep a configurable voice concurrency limit and memory budget for game clients.

## Variety target: 100 million outputs

Do not store 100 million audio files. Create a compositional system where output variety comes from:
- original character voice identities;
- supported languages and pronunciation variants;
- dialogue text and phonetic realization;
- emotion and intensity;
- delivery style and prosody;
- pacing, pauses, emphasis, and non-verbal reactions;
- optional radio/acoustic profiles.

The number of possible combinations is not the same as 100 million verified high-quality voices. Track unique generated outputs, intelligibility, naturalness, pronunciation accuracy, emotion accuracy, and repetition rate separately. Never inflate the count by treating trivial parameter changes as meaningful new voices.

## Data and training requirements

- Use recordings with documented rights and speaker consent, including explicit permission for model training and commercial game use.
- Maintain dataset manifests, speaker/language metadata, consent/licence records, train/validation/test splits, and hashes.
- Balance data across languages, accents, genders/voice ranges, and emotional delivery; avoid claiming universal language coverage from a small dataset.
- Keep speakers separated across splits where appropriate to test voice generalization.
- Review each language with native speakers and a repeatable listening rubric.
- Do not train on scraped voice recordings with unclear rights or use voice cloning to impersonate real people.

## BattleZ0ne-only integration contract

This module serves BattleZ0ne only. Other ARIA projects must not silently reuse its character registry, voice profiles, model checkpoints, or game-specific dialogue assets. Any future cross-project reuse would require a separate explicit product decision.

Suggested event shape:

```json
{
  "character_id": "commander_001",
  "language": "tr-TR",
  "text": "Bir sonraki emri bekleyin.",
  "emotion": "confident",
  "intensity": 0.45,
  "delivery": "radio",
  "radio_profile": "field_radio_v1",
  "context": "mission_briefing"
}
```

Suggested engine interface:
- synthesize(event) -> audio stream or audio asset reference
- list_voice_capabilities(character_id) -> languages and supported delivery/emotion labels
- preview_voice(profile, sample_text, settings) -> temporary preview
- validate_dataset(manifest) -> rights/metadata/format report
- evaluate_model(model_version, test_suite) -> per-language quality report

## Quality gates

A language/voice is not marked production-ready until:
- pronunciation and text fidelity pass native-speaker review;
- emotional intent is recognizable without becoming exaggerated;
- laughter and non-verbal reactions sound intentional and fit the character;
- radio processing does not destroy intelligibility;
- latency, memory, and concurrency meet the target device budget;
- licensing and consent records are complete.

## Phased implementation

**Phase 0 — Contract and tests**
- Add event schema, voice registry schema, deterministic cache key, and validation tests.
- No model training.

**Phase 1 — Local prototype**
- One or two priority languages, a small set of original fictional voice profiles, basic emotion/delivery controls, laughter/reaction events, and radio effects.
- Use consented/licensed training material only.
- Run locally and measure quality and latency.

**Phase 2 — Expressiveness**
- Improve subtle emotion, natural pauses, character consistency, and non-verbal reactions.
- Add native-speaker evaluation and automated regression tests.

**Phase 3 — Language expansion**
- Add languages in measured batches; each language gets its own data, pronunciation tests, and human review.

**Phase 4 — Scale**
- Optimize inference, batching, caching, quantization, and device-specific runtimes.
- Measure output diversity and quality; pursue the 100-million-variety target only after the quality gates hold.

## Important limitations

This document is a build plan, not a trained model. The repository does not yet gain realistic speech, laughter, or multilingual synthesis merely by adding this specification. Model selection, training data acquisition, compute requirements, implementation, and listening tests remain future work.
