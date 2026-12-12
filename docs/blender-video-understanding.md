# Blender-first video understanding plan

## Goal

Make ARIA answer detailed questions about an authorized Blender tutorial by
connecting what is visible on screen, what the instructor says, and when each
operation happens. The system must distinguish observed facts from inference
and must be able to say when a shortcut, value, or UI action is not legible.

This is a staged engineering target, not a claim that the current ARIA model
already understands video or Blender.

## Evidence pipeline

1. **Authorized intake** — accept a user-owned or licensed local video. Preserve
   source identity, rights/review status, file hash, duration, and language.
   Never treat a public URL as permission to download or train.
2. **Media timeline** — inspect streams, extract bounded frames, extract audio,
   and retain actual timestamps. Frame sampling is for navigation; important
   transitions may require denser sampling around detected changes.
3. **Speech timeline** — use a vetted ASR provider that returns timestamped
   segments, not just one long transcript. Keep original language and optional
   translated text separate.
4. **Visual timeline** — a capable vision provider should describe Blender UI
   context, selected object, editor type, visible operation, readable values,
   node graph structure, and visible scene changes. OCR output must retain
   coordinates and timestamp evidence.
5. **Cross-modal alignment** — align narration with visual changes. A spoken
   instruction is not proof that the action happened; a visible UI change is
   not proof of the instructor's intention.
6. **Event ledger** — represent each operation with start/end time, event type,
   visual evidence indexes, transcript evidence indexes, observed values,
   inferred intent, confidence, and uncertainty.
7. **State and action graph** — connect operations into sequences such as
   select object → enter Edit Mode → modify geometry → add modifier → adjust
   parameter → inspect result. Record prerequisites and resulting state only
   when evidence supports them.
8. **Question answering** — retrieve relevant timeline events and answer with
   timestamps and evidence references. If the video does not show a value or
   shortcut clearly, ARIA must say it cannot verify it.
9. **Learning preparation** — convert reviewed, rights-cleared material into
   structured notes and examples. Keep raw media, transcripts, derived notes,
   and training approval as separate records. No automatic model-weight updates
   from unreviewed videos.

## Blender event vocabulary

The first domain profile covers:

- scene overview and object selection;
- viewport/editor navigation and visible shortcuts;
- mesh modeling operations and mode changes;
- modifiers and their visible settings;
- Geometry Nodes, node types, links, and socket values;
- materials, shader nodes, textures, and UV work;
- lights, cameras, composition, and rendering;
- keyframes, animation curves, rigging, and constraints;
- simulations and other supported Blender workflows.

For node graphs and numeric settings, store node/socket names, values, and
connections only when they are legible or provided by a trusted project file.
Do not hallucinate hidden settings from the final render.

## Current code boundary

- `aria/agent_video.py` performs bounded local metadata inspection, frame
  extraction (up to 600 frames / 256 MiB total, 1 MiB per frame, up to 1920 pixels wide), and audio extraction.
  Sampling automatically widens its interval when needed to cover the full video
  within the requested frame budget.
  Extracted frames include FFmpeg presentation
  timestamps parsed from the frame log; extraction fails closed if timestamps
  cannot be matched to output frames.
- `aria/agent_video.py` also offers scene-aware sampling: the pipeline
  reserves a bounded frame budget for uniform coverage and FFmpeg-detected
  scene changes. When timestamped narration is available, it token-matches the
  user's question against transcript segments and reserves up to one quarter
  of the total budget for extra frames at relevant segment midpoints. These
  frames are labeled `question_focus` and retain the actual FFmpeg timestamp.
  Near-duplicate evidence timestamps are removed. This can improve coverage of
  a requested operation, but sparse sampling still cannot guarantee capture
  of every mouse click, keystroke, or brief parameter edit.
- `aria/agent_video_pipeline.py` composes the media and analysis adapters into the workspace-scoped `video.analyze_file` Agent tool.
- `aria/agent_audio.py` validates WAV input and delegates to an explicitly
  injected transcription callable. It accepts plain text or timestamped
  segments. `aria/agent_whisper_local.py` can adapt an already-installed local
  Faster-Whisper model; the package and model weights are not bundled.
- `aria/agent_video_ocr.py` optionally runs an already-installed local
  Tesseract executable over extracted JPEG frames. It returns word-level text,
  normalized bounding boxes, confidence values, and exact source-frame
  timestamps. The engine and language packs are not bundled.
- `aria/agent_video_analysis.py` defines a provider-neutral, evidence-indexed
  analysis contract and validates timestamped events, including temporal
  alignment between cited frame, transcript, and OCR evidence. Results include
  frame paths, timestamps, transcript excerpts, and OCR box details. It also
  builds a chronological Blender operation graph from validated events, with
  evidence references and optional before/after state continuity markers.
  Graph edges mean "next observed event" only; they do not claim causation.
- `compare_blender_operation_graphs(first_graph, second_graph)` compares two
  analyzed tutorial graphs using transparent normalized-token overlap, prioritizing
  the operation label and event type. Candidate matches retain each video's own
  timestamps and visual/audio/OCR evidence references. Unmatched operations are
  reported separately. It also reports visible interaction-method, shortcut,
  menu-path, and parameter differences when the analyzer supplied those fields,
  and flags relative-order changes among matched operations. Unknown or unreadable
  values remain unavailable. This is lexical similarity, not proof that two
  workflows are semantically identical; order is not dependency or causality.
  It does not retain videos, create a training corpus, or update model weights.
  The comparison is available as the workspace tool
  `video.compare_blender_graphs`.

- `aria/agent_ollama_video.py` can send bounded local JPEG frame batches to an
  explicitly installed Ollama vision model over loopback only. It can also
  answer a question from the validated event ledger and cite event indexes.
  It is an experimental adapter, not yet end-to-end validated; no model is
  bundled.
- Dedicated OCR is now an optional local Tesseract adapter. OCR accuracy has
  not been measured on Blender tutorials, and no Blender project parser is
  bundled. OCR text is a reading aid and must be checked against its source
  frame by the vision model.
- `training/video_transcript_ingest.py` parses user-supplied SRT/VTT captions
  into timestamped review records; training approval remains false.

## Wiring the current local prototype

The trusted application can compose the current adapters like this after the
user has installed FFmpeg, Tesseract with the required language packs, a
compatible vision model in Ollama, and (optionally) Faster-Whisper with its
local model directory:

```python
from aria.agent_kernel import ToolRegistry
from aria.agent_video import VideoIntake
from aria.agent_video_analysis import VideoAnalyzer
from aria.agent_ollama_video import OllamaLocalVideoProvider
from aria.agent_video_pipeline import BlenderVideoPipeline
from aria.agent_audio import AudioTranscriber
from aria.agent_whisper_local import FasterWhisperLocalTranscriber
from aria.agent_video_ocr import TesseractVideoOCR

workspace = "/path/to/authorized/video-workspace"
vision = OllamaLocalVideoProvider(
    workspace,
    model="name-of-a-vision-model-already-installed-locally",
)
asr = AudioTranscriber(
    workspace,
    transcriber=FasterWhisperLocalTranscriber(
        "/path/to/a/faster-whisper-model-directory-already-installed-locally"
    ),
)
pipeline = BlenderVideoPipeline(
    VideoIntake(workspace),
    VideoAnalyzer(vision),
    audio_transcriber=asr,
    ocr=TesseractVideoOCR(workspace, languages="eng+tur"),
)
registry = ToolRegistry()
pipeline.register(registry)
```

This enables the `video.analyze_file` tool for local visual analysis and
timestamped speech alignment and optional OCR. Both model directories, the
Faster-Whisper package, Tesseract, and its requested language packs must already
be installed. The example does not download models or make the feature
production-ready.

## Milestones

### A. Reliable media timeline
- Verify FFmpeg presentation timestamps against real sample videos on supported
  platforms.
- Evaluate scene-change-aware sampling on real Blender tutorials; add
  question-focused resampling around uncertain events and important actions.
- Integrate a vetted ASR provider that emits timestamped segments and language
  metadata; the current audio adapter accepts this format, but no ASR model is
  bundled.
- Enforce workspace-safe access for generated frames and audio.

### B. Blender visual perception
- Integrate a vetted vision model capable of reading Blender UI screenshots.
- Detect editor context, selected objects, visible controls, node graphs, and
  scene-state changes.
- Preserve OCR boxes and per-observation evidence.
- Add confidence calibration and explicit unknown/illegible states.

### C. Cross-modal reasoning
- Align speech segments with visual operations.
- Extend the current chronological operation graph into a reviewed dependency
  graph; do not infer prerequisites or causality from temporal order alone.
- Support questions such as “Which modifier was added?”, “What changed after
  this node was connected?”, and “At what point did the camera move?”
- Answer with timestamp citations and uncertainty.

### D. Blender task transfer
- Convert reviewed tutorial steps into structured, reproducible instructions.
- Where possible, compare the tutorial's stated result with a Blender project
  file or a rendered checkpoint.
- Only later connect verified steps to a separately permissioned Blender
  automation tool. Video analysis itself must never execute commands in Blender.

### E. Evaluation before release
- Build a small benchmark from authorized tutorials and human-reviewed labels.
- Measure event recall, timestamp error, OCR/value accuracy, shortcut accuracy,
  node-graph accuracy, and unsupported-claim rate.
- Test different Blender versions, UI scales, languages, resolutions, and
  tutorial styles.
- Do not call the feature complete until independent review confirms reliable
  timestamp-grounded answers.

## Non-goals and safeguards

- No DRM, login, paywall, or platform restriction bypass.
- No copying full copyrighted tutorials into training data without permission.
- No automatic upload of private project videos to third-party providers.
- No pretending a transcript alone is visual understanding.
- No pretending sparse sampled frames capture every action.
- No automatic execution of tutorial instructions or scripts.


### Geometry Nodes structure capture

The operation graph preserves a bounded, evidence-linked snapshot of visible
Geometry Nodes information for each event: node type and label, readable input
socket values, and visible source/destination node and socket labels. Unknown
or unreadable values stay explicitly unknown; missing information is not
reconstructed. The limits are 100 nodes, 50 input sockets per node, and 200
links per event, with additional per-video caps of 500 nodes, 2,500 input
sockets, and 1,000 links. This is a visual/OCR-assisted record,
not a native Blender project parser, and it cannot guarantee that every
off-screen node or link is captured.


When two matched events both contain captured Geometry Nodes snapshots, the
cross-video comparison also reports node labels/types present in only one
snapshot, changed readable input socket values, and visible links present in
only one snapshot. Matching uses the captured node type plus label; it is not
a Blender-native semantic graph matcher. A missing node or link can mean that
it was outside the sampled view, not that it did not exist in the project.


### Geometry outcome evidence

For Geometry Nodes events, the local vision prompt also requests a separate
viewport-outcome record: visible object/region, before and after observations,
the directly observed change, confidence, uncertainty, and the indexes of
supporting sampled frames. The analyzer rejects outcome references that do not
belong to the event's visual evidence. Cross-video comparison places these
records side by side and flags differing observed-change descriptions. This
does not prove that a particular node caused the result: it records a
time-aligned visual observation, and sparse frames may miss intermediate
operations or other causes.


### Candidate alternative-method discovery

Cross-video comparison can additionally flag candidate pairs where the recorded
viewport-outcome descriptions overlap lexically but the captured Geometry Nodes
snapshots differ (node types/labels, socket values, or visible links). This is
a review aid for finding potentially different workflows that may produce a
similar visible result. It does not establish that the final meshes are
equivalent, that the workflows are interchangeable, or that the same result
was reached. Both videos still need visual review, and the bounded candidate
scan may report truncation for large comparisons.



### Searchable Blender knowledge records

Each Blender analysis also emits bounded `blender_knowledge_records` built
from the observed operation graph. Records index operation names, summaries,
visible interaction methods, shortcuts, menu paths, observed parameters,
Geometry Nodes labels, and viewport outcome descriptions. Each record keeps
its event timestamp, confidence, uncertainty, and visual/audio/OCR evidence
indexes. The provider-neutral helper `search_blender_knowledge_records`
ranks supplied records using transparent lexical token overlap.

This is currently an in-memory result format and search helper, not a durable
cross-session database or automatic ingestion of arbitrary YouTube URLs.
Source videos are not retained by these records, and `training_approved`
remains false. A future persistent library must separately record source
rights, user approval, and provenance before storing material across sessions
or considering any training use. Search scores are lexical relevance hints,
not semantic understanding.

### Evidence-linked procedure drafts

Blender analysis responses now include a `procedure_recipe` draft assembled from
the chronological operation graph. Each observed step can include its timestamp,
operation and summary, visible interaction method/shortcut/menu path, bounded
parameter values, described before/after state, viewport outcome, confidence,
uncertainty, and visual/audio/OCR evidence indexes.

Each recipe step also carries evidence counts and a `review_required` flag.
Review flags identify missing visual/audio/OCR evidence, an unidentified
interaction method, missing observed parameters, an incomplete before/after
state transition, or an unobserved viewport result. Low-confidence steps are
also marked for review. The recipe reports the total number of steps requiring
review; these flags are prompts for human inspection, not a calibrated quality
score.

The recipe is deliberately marked `execution_ready: false`. It is a
human-reviewable reconstruction, not an executable Blender script or a
guaranteed complete tutorial. Scene sampling can miss brief actions; hidden UI,
unreadable values, skipped intermediate states, and ambiguous narration must
be checked against the cited source frames before someone follows the steps.
