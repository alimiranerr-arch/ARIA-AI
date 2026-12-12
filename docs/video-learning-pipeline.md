# ARIA video-learning pipeline

## Programming source quality review

- The workspace-scoped source catalog exposes
  `video.catalog_review_curriculum_source` for a human to record a quality
  decision on a catalogued programming lesson. The reviewer must confirm the
  full source ID and provide a language-match decision plus five 1-to-5 ratings:
  topic relevance, level fit, coverage completeness, teaching clarity, and
  practical examples.
- An accepted decision is rejected by validation unless the reviewer marks
  the language as matching and every rating is at least 3. The review record
  stores the reviewer-supplied values and timestamp; this is a human assessment,
  not automated video inspection or a guarantee that the lesson is correct.
- Review status is independent of media rights. Rights remain unknown unless
  separately established through an authorized process. Catalog review does
  not download media, fetch captions, ingest or analyze a video, approve
  training, or update model weights. Training approval and model-weight update
  flags remain false.

## Current implementation on the Agent feature branch

- `aria/agent_video.py` inspects local video metadata with ffprobe, extracts
  up to 600 JPEG frames (maximum 256 MiB total per extraction), and extracts mono
  PCM WAV audio with FFmpeg. Frame timestamps are read from FFmpeg's
  presentation-time log; extraction fails closed if timestamps cannot be
  matched to the generated frames.
- `aria/agent_audio.py` validates local WAV files and delegates to an
  explicitly injected transcription callable. The callable may return plain
  text or timestamped segments. Plain text is never assigned invented
  timestamps.
- `aria/agent_whisper_local.py` optionally adapts an already-installed local
  Faster-Whisper model to timestamped segments. The `faster-whisper` package and
  model directory must be installed separately; ARIA does not download weights.
- `aria/agent_video_analysis.py` validates timestamped domain-specific events
  (Blender, programming, or general) and checks that cited frame, transcript,
  and OCR evidence is temporally aligned.
  Events retain OCR word text, confidence, normalized bounding boxes, and
  source-frame timestamps. OCR words also receive a coarse screen-region hint
  (top/left/right/bottom/central area). This is a low-confidence layout heuristic,
  not proof that a specific Blender editor or panel was identified. It registers
  the workspace-scoped `video.analyze_blender` Agent tool.
- `aria/agent_ollama_video.py` sends bounded JPEG batches to a vision-capable
  Ollama model already installed on the same machine. It is restricted to a
  loopback HTTP endpoint, disables proxies and redirects, and treats model
  output as untrusted. No model is downloaded or bundled.
- Blender UI-region evidence is represented separately from the event's
  general editor label. The vision response must cite supplied frame indexes,
  optional OCR observation indexes, concrete visual anchors, confidence, and
  uncertainty for each identified editor. The validator rejects references
  that do not belong to the event's visual/OCR evidence. Coarse OCR screen
  position and OCR text alone cannot identify an editor. These records are
  retained in the operation graph and review-only knowledge notes. This is a
  stricter extraction contract, not a verified accuracy claim.
- Blender operation nodes also retain selected-object and active-tool
  observations with their own frame citations, plus evidence indexes for the
  operation and observed state change. A named selected object, active tool,
  or operation is rejected unless it cites supplied visual evidence. The
  vision instructions require a visible selection highlight plus readable
  name for object selection, and an explicit active-tool indicator or label
  for tool identity. Unknown is preferred over guessing. These are extraction
  constraints only; recognition accuracy has not yet been validated on real
  tutorial footage.
- The generated Blender procedure recipe now expands each observed event into
  a numbered lesson step with editor, selected object, active tool, operation,
  parameters, before/after state, and separate evidence indexes. Each step
  includes a manual verification target and source-observed result, while
  coverage counters expose missing citations or missing observations. The
  recipe explicitly labels ordering as observed chronology, not causal
  dependency. It remains a non-executable draft and is never marked ready to
  replay automatically.
- Blender analysis also emits a learner-facing `teaching_module` draft:
  evidence-linked lesson steps, explicit learning objectives, source-grounded
  self-check questions, and a guided-repeat exercise only when the source
  actually exposes a repeat method. Missing actions, parameters, state
  transitions, and prerequisites are marked as missing rather than invented.
  This is an educational outline, not a validated course or proof of learning.
- `aria/agent_video.py` provides a bounded scene-aware sampler used by the
  composed pipeline. It combines uniform full-video coverage with FFmpeg-
  detected visual scene changes. When timestamped narration is available, the
  pipeline token-matches the user's question against transcript segments and
  reserves up to one quarter of the frame budget (maximum 20 requested moments)
  for extra frames around the most relevant segment midpoints. Each focused
  frame retains its actual FFmpeg timestamp and is labeled
  `question_focus`. This is sparse sampling, not frame-by-frame capture, and
  it can still miss brief UI actions.
- `aria/agent_video_ocr.py` optionally runs a preinstalled local Tesseract
  engine on extracted frames. It records word-level text, normalized bounding
  boxes, confidence, and source-frame timestamps.
- `aria/agent_video_pipeline.py` composes local media intake, optional
  timestamped transcription and OCR, and domain-specific analysis into the
  workspace-scoped `video.analyze_file` Agent tool. Its `domain` argument
  selects `blender`, `programming`, or `general`. When an injected analyzer
  returns evidence-grounded events, the pipeline writes their knowledge records
  to the workspace library. OCR can be disabled by omitting the adapter; the
  engine and language packs are not bundled.
- `training/video_knowledge_store.py` stores evidence-linked notes in
  `.aria/knowledge/video_knowledge.sqlite3` using SQLite transactions and
  workspace path checks. It deduplicates by domain, source, event index, and
  timestamp; stores no source video; and keeps every record pending review with
  training approval false.
- The library registers `video.knowledge_search`,
  `video.knowledge_related`, `video.knowledge_review_queue`,
  `video.knowledge_topic_progress`, and `video.knowledge_stats` as read-only Agent tools. Search uses transparent
  lexical token overlap, not semantic retrieval. Its tokenizer preserves
  Unicode letters and common code-language symbols such as `C++` and `C#`,
  so Turkish and multilingual queries are not reduced to ASCII-only fragments.
- `video.knowledge_related` finds candidate links between records using
  shared source-derived terms and returns both records' provenance, timestamps,
  evidence references, and review states. Links stay within the same domain by
  default; cross-domain linking requires an explicit flag. Rejected records are
  excluded, pending records are visibly labelled, and the result explicitly
  warns that lexical overlap does not prove semantic equivalence or causation.
- `video.knowledge_lesson_draft` composes a topic-level draft from multiple
  source records in one domain. It uses accepted records by default (pending
  records require an explicit option), excludes rejected records, and requires
  evidence from at least two distinct sources before the status becomes
  `draft`. Each section retains its source ID/reference, timestamp, event index,
  evidence indexes, review state, and available observed context. Learning
  objectives are direct source-summary references, not independently invented
  claims. Structured value differences from `video.knowledge_compare` are
  carried into the draft as unresolved review candidates. No prerequisite,
  missing step, code, or expected output is fabricated. Practice prompts are
  limited to explaining a source observation in the learner's own words;
  review questions ask only what the cited source showed. Each activity keeps
  its source timestamp and evidence indexes; practice and grading are never
  executed automatically. These are source-recall prompts, not adaptive
  teaching or validated assessment. The result is an unvalidated retrieval-based draft, not a
  certified course, semantic synthesis, or model training.
- `video.knowledge_curriculum_map` maps stored programming knowledge records
  onto all 150 planned language tracks and separately maps Blender records onto
  its listed focus areas. Matching is conservative exact-name token overlap,
  with extra phrase requirements for one-letter language names. Accepted records
  are included by default; pending records require an explicit option, and rejected
  or needs-correction records are excluded. The report shows linked records,
  distinct sources, review states, and which curriculum labels still have no linked
  knowledge. This does not fill or verify the 600 planned video slots, certify that
  a language or Blender topic is fully covered, measure learner mastery, or train
  model weights. It is a source-coverage map, not a completion certificate.
- `video.knowledge_topic_progress` reports topic-matched content coverage within
  one domain. It counts matched records, distinct sources, review states, observed
  event types, and records with visual/audio/OCR evidence. Accepted records form
  the default active coverage; pending records are included only by an explicit
  option, while rejected and needs-correction records never contribute. Its evidence percentage is the
  share of active matched records with at least one evidence reference, not a
  completeness score or learner mastery measure. The result retains source IDs,
  timestamps, event indexes, evidence references, and review states, and explicitly
  reports that no learner mastery or model-weight update was measured. Matching
  is lexical, not semantic; an empty library correctly reports insufficient evidence.
- `video.knowledge_compare` compares only explicitly observed scalar values
  stored under the same structured field name (for example, a captured
  parameter) across different sources. It returns both source references,
  timestamps, evidence indexes, and the differing values for human review.
  Different values are not automatically called contradictions: software
  versions, settings, contexts, or extraction mistakes may explain them.
  Rejected records are excluded, and pending records can be filtered out.
  Neither tool merges records or approves model training.
  This is a transparent relationship hint, not a semantic knowledge graph.
  The library is durable across process restarts but is local to the configured
  workspace.
- Human review runs locally with
  `python -m training.video_knowledge_store --workspace .`. The reviewer sees
  the source, timestamp, summary, and evidence references, then chooses accept,
  reject, or needs-correction and must retype the full record ID. Review writes
  are deliberately not registered as Agent tools.
- Acceptance is a quality decision, not training approval. Every reviewed
  record keeps `approved_for_training=false`; no model weights are changed.
  Reviewer notes and timestamps are stored, and statistics report actual
  pending/accepted/rejected/correction-needed counts.

These components provide a usable integration structure, but they have not
yet passed the combined test suite or an end-to-end evaluation against real
Blender tutorials. A local vision model may fail to read small UI text,
shortcuts, or dense node graphs. Do not describe the feature as reliable
semantic video understanding until those limits are measured.

## Existing caption intake

`training/video_transcript_ingest.py` parses user-provided SRT/WebVTT captions
while retaining source ID, source URL, language, cue timestamps, and text.
Records remain `review_status=pending` and
`approved_for_training=false` until rights and quality review.

## Next implementation milestones

1. Select a vision-capable local model compatible with the user's hardware and
   validate it on Blender UI screenshots.
2. Select and evaluate a local ASR model that emits accurate timestamped
   segments and language metadata.
3. Evaluate scene-change-aware sampling and question-focused resampling on
   authorized tutorial clips, measuring whether relevant short actions are retained.
4. Measure OCR accuracy on Blender UI text, then associate recognized labels with
   timestamped interface regions. Add conservative UI-state extraction for the
   active editor, selected object, visible tool, mode, node names, socket links,
   numeric settings, and keyframe changes; emit unknown when evidence is weak.
5. Build a timestamped operation ledger and state/action graph that separates
   what the video visibly shows from what the instructor says or the model
   infers.
6. Add question answering that cites timestamps and evidence, and explicitly
   says when a detail is unreadable or unsupported.
7. Create a rights-cleared Blender tutorial benchmark with human-reviewed
   labels. Measure timestamp accuracy, event recall, shortcut/value accuracy,
   node-graph accuracy, and unsupported-claim rate.
8. Only after evaluation, separately design a controlled training-data export
   process. Human acceptance in the knowledge library must never silently
   approve training or alter model weights.

## Parallel learning domains

- `programming` events use a dedicated event vocabulary for concepts, code, syntax, API usage, commands, errors, debugging, tests, outputs, project structure, and tooling.
- `blender` remains a first-class specialist domain with its existing geometry, operation-graph, and procedure-recipe analysis.
- The shared `video.analyze_file` workflow accepts an explicit domain so the same authorized local-media intake can serve either specialty without treating Blender as a programming-language track.
- The programming curriculum and Blender specialty plan are tracked separately; a source in either track does not count as analyzed or learned until its own evidence and review stages are complete.

## Rights and privacy

A public video URL is not permission to download, copy captions, or train.
Process only user-owned, licensed, or otherwise authorized media. Do not bypass
access controls or platform restrictions. Do not silently upload private videos
to third-party services; the current Ollama adapter is local-only. Keep source
provenance, rights status, timestamps, raw media, derived notes, and training
approval as separate records.

## Completion criteria

ARIA may be described as understanding a Blender tutorial only after the
pipeline has been tested end-to-end with a compatible vision model and
timestamped ASR provider, produces evidence-grounded answers, and passes
independent human-reviewed evaluation across multiple Blender versions,
languages, UI scales, and tutorial styles.

## Source catalog and current candidate

- `training/video_source_manifest.json` is ARIA's source catalog. It records
  provenance, rights-review status, ingestion status, content-analysis status,
  and training approval as separate fields.
- The user-supplied Blender tutorial
  (`https://www.youtube.com/watch?v=z-Xl9tGqH14`) is currently recorded as
  `not_ingested` and `not_analyzed`. Only its page title was observed; the
  video contents have not been inspected. Rights status is unknown and
  training approval is false.
- Adding a URL to the catalog does not fetch the video, copy captions, analyze
  its contents, retain its media, or update ARIA's model weights. Continue only
  with user-owned, licensed, or otherwise authorized media and permitted
  caption files; do not bypass platform restrictions.

## Workspace source-catalog tools

- Programming candidates can now be assigned to a specific curriculum slot by
  passing both `curriculum_track_id` (for example, `lang-001`) and
  `curriculum_slot` (1–4) to `video.catalog_add_youtube`. ARIA validates the
  track against the current 150-language curriculum and prevents a second
  candidate from occupying the same track/slot. Catalogued URLs remain pending
  rights review and are not treated as verified or analyzed.
- The read-only `video.curriculum_slots` tool shows the four slots for one
  language or all 150 languages, including empty slots and each catalogued
  candidate's separate rights, review, ingestion, and analysis states. This is
  source-slot bookkeeping only; it does not discover URLs or fetch video content.
- `training/video_source_catalog.py` provides a workspace-contained JSON catalog
  and registers `video.catalog_add_youtube` (WORKSPACE) and
  `video.catalog_list` (READ_ONLY). YouTube URL handling is offline: it only
  validates and canonicalizes individual watch URLs; it does not call YouTube,
  download media, or retrieve captions.
- The catalog rejects non-HTTPS URLs, unapproved hosts, playlist/channel URLs,
  credentials, custom ports, malformed video IDs, path traversal, symlinks,
  oversized catalogs, and duplicate video IDs. Writes use a temporary file
  followed by atomic replacement.
- New entries always begin with unknown rights, pending review,
  `not_ingested`, `not_analyzed`, and training approval false. A catalog entry
  is only a source lead, not evidence that ARIA has watched or learned from it.

## Software-first 150-language curriculum (600-video target)

- `training/programming_language_curriculum.json` defines 150 unique language
  tracks, four distinct source slots per language, and a target of 600 videos.
- The current counters intentionally remain at zero: no 600-video set has been
  verified, ingested, or analyzed. Empty source slots are not fabricated URLs.
- The local Ollama vision adapter supports both the Blender specialist profile
  and the programming tutorial profile. Programming uses its own event schema
  and prompt: it extracts only legible code, named APIs, commands, errors,
  observed debugging changes, outputs, project paths, tools, and dependencies,
  each tied to frame/transcript/OCR evidence. The question-answer prompt also
  switches domain context and explicitly forbids invented code, dependencies,
  command effects, fixes, or expected output. It must not complete cropped code
  or claim correctness without evidence. This enables the software-first path
  in code; it does not mean a compatible local model is installed or that any
  video has yet been analyzed.
- Programming analysis now returns a learner-facing `teaching_module` draft
  containing evidence-linked lesson steps, learning objectives, practice
  exercises, and source-grounded review questions. Missing code or details are
  marked explicitly. Exercises are drafts for human review, not proof that the
  code is correct or safe to run.
- Programming lesson drafts now attach a per-step code/command review checklist
  and a course-level practice-safety policy. Video-derived code and commands
  are never auto-executed; reviewers are told to inspect secrets, dependencies,
  permissions, network access, and destructive side effects before trying
  anything in a separate practice workspace. The checklist is a review gate,
  not a claim that a security scan or correctness check has already run.
- Programming practice activities are now selected by observed event evidence:
  explain/reproduce, trace a shown output, review an observed debugging change,
  inspect command intent without running it, map visible project structure, or
  identify explicitly named tooling. Each activity points back to its source
  event and evidence indexes; no activity is emitted when its required source
  observation is absent. These are practice drafts, not automatically graded
  exercises.
- To analyze an authorized local programming tutorial, call
  `video.analyze_file` with `domain="programming"`; Blender remains a separate
  `domain="blender"` path. The complete analysis, including the teaching
  module, is included in the pipeline result.
- ARIA has two substantial parallel learning pillars: software development (the 150-language / 600-video curriculum) and Blender as a separate 3D specialty. Blender covers modeling, sculpting, UV mapping, materials, lighting, rigging, animation, simulation, Geometry Nodes, rendering, and Blender Python. Blender is not excluded and is not counted among the 150 programming-language tracks.
- For each source, the intended sequence is URL/title verification, rights and
  access review, authorized transcript or local-media intake, timestamped
  content extraction, human/evidence review, and creation of searchable
  knowledge records. Model-weight training is a separate optional process and
  is never implied by adding or analyzing a source.

## One-call local Ollama wiring

Applications that already have a configured `VideoIntake` can construct the
pipeline with `BlenderVideoPipeline.with_local_ollama(intake, model="...")`.
This explicitly connects `OllamaLocalVideoProvider` to `VideoAnalyzer` and
keeps optional ASR/OCR providers injectable. The model name must refer to a
vision-capable model already installed in the local Ollama instance. This
factory does not install, download, or preflight the model, and it does not
make remote requests; Ollama access remains restricted to a loopback endpoint.
Call `analyze_file(..., domain="programming")` for software tutorials or
`domain="blender"` for Blender tutorials. If no local vision model is
available, analysis cannot proceed; no video has been analyzed merely by
constructing the pipeline.


## Local speech recognition for games and Agent Mode

- `aria/agent_speech.py` provides `FasterWhisperLocalProvider`, an optional
  local ASR adapter. It requires the `faster-whisper` Python package and an
  already-downloaded model directory on the same machine. It sets
  `local_files_only=true`; constructing it never downloads model weights or
  contacts a hosted transcription service.
- Configure it in trusted application composition code:
  `provider = FasterWhisperLocalProvider("models/whisper-small", language="tr")`
  then `speech = AudioTranscriber(workspace, transcriber=provider)`, and pass
  `speech_transcriber=speech` to `AgentRunner`. Model path and device must
  match the actual machine and installed model.
- `AgentRunner.run_voice_input(audio_path, context)` transcribes a workspace-
  relative mono PCM WAV and returns the transcript for display/verification.
  The application must show the recognized text and ask the player/user to
  confirm or edit it. Only a second call with `confirm_transcript=True` routes
  the confirmed text into normal Agent Mode planning and permission checks.
- This API is designed for game frontends to submit recorded microphone chunks
  or utterances as WAV files. It does not itself request microphone permission,
  capture live microphone audio, or wire a particular game's UI. The game must
  provide a push-to-talk/recording interface and save audio into the configured
  workspace using the required mono PCM WAV format.
- Recognition currently returns timestamped text segments and detected
  language metadata through the provider. It is not an independent audio-
  understanding model: transcript confirmation is the user-visible
  verification step. Low-confidence/noisy speech should be shown for correction,
  not silently treated as a command. The current adapter does not expose a
  calibrated confidence threshold, and no Turkish game-audio benchmark has
  been run.
- This speech path is shared Agent Mode infrastructure; games can call the
  same `run_voice_input` bridge rather than implementing a separate command
  interpreter. Video analysis can use the same configured `AudioTranscriber`
  to align narration with frames when the application injects it into the
  video pipeline.
- No microphone capture, speech recognition, game frontend integration, or
  end-to-end voice task has yet been executed or validated in this repository.

## Explicit training-rights approval

Video knowledge records are initially pending and never training-approved. A human must first accept a record's factual/source review, then separately call `VideoKnowledgeStore.approve_for_training` with the full record ID typed again, the license name and HTTPS license reference, the permission basis, reviewer identity, and review date. The store rejects approval for pending/rejected/needs-correction records and records the rights-review metadata. Existing SQLite databases are migrated from the former permanently-disabled approval constraint while preserving their records.

This is an explicit human assertion, not an automated legal determination. It must only be used when the reviewer is authorized to confirm that the material may be used for model training. Approval does not itself train the model; approved records still need quality review, dataset export/preparation, and a deliberate training run. No video is considered analyzed or approved merely because its URL is catalogued.

