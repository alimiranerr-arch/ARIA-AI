# ARIA universal source ingestion and analysis architecture

## Product goal

ARIA should accept a broad range of user-provided source references and authorized local files, identify what each source actually contains, analyze it at the appropriate level, and turn verified findings into useful outputs such as original lessons, code, diagrams, Blender scenes, and animations.

This is a staged engineering target, not a claim that the current model can already do these things.

## Core rule: a URL is a reference, not guaranteed access

Support adapters for:
- Ordinary public web pages and documentation.
- Git repositories and individual source files.
- Public video pages and user-provided local video files.
- Audio files and authorized transcripts/captions.
- PDFs, office documents, and images.
- 3D assets and Blender project files.
- Structured data and API responses where access is authorized.

Every connector must classify a source as one of:
- `accessible`: fetched or opened successfully.
- `partial`: only some content is available.
- `login_required`: account authentication is required.
- `permission_required`: explicit permission or license is required.
- `blocked_by_platform`: platform restrictions prevent access.
- `not_found`: missing or deleted.
- `unsupported`: no adapter exists.
- `failed`: technical error.

Never pretend a blocked or partial source was fully reviewed. Never bypass authentication, paywalls, DRM, rate limits, or platform controls. Do not scrape private content or expose credentials.

## Source intake and provenance

Each source record should preserve:
- Stable source ID and original URL.
- Source type, title, publisher/creator when known.
- Retrieval time, content revision or ETag where available.
- Access status and reason for partial/unavailable access.
- License/terms URL and rights-review status.
- Media duration, page count, language, and file hashes when applicable.
- Derived artifact IDs and timestamps/page/line anchors.

Derived notes, code, images, and animations must link back to their source locations. Keep user-private sources private; do not upload them to third parties by default.

## Modality-specific analysis

### Web and documents
Extract headings, paragraphs, tables, code blocks, page/line references, figures, and metadata. Preserve citations and distinguish direct source facts from ARIA's interpretation.

### Video
Use timestamped scene-change-aware frame sampling, OCR for visible text, audio extraction where permitted, speech recognition with timestamps, and temporal alignment. Do not reduce video to transcript alone. Return scene summaries, important moments, visual evidence, and uncertainty.

### Code and repositories
Identify language, framework, dependencies, entry points, build/test instructions, and license. Build a dependency graph, inspect code statically, and run tests only in a sandbox. Generated code must never execute on the host with unrestricted privileges.

### Blender and 3D
Inspect project metadata, objects, meshes, materials, cameras, lights, modifiers, constraints, keyframes, animation curves, and render settings. For original output, generate a reproducible Blender Python script or .blend artifact with a clear scene brief, object hierarchy, materials, camera, lighting, animation timeline, and render settings. Validate by opening/rendering in a compatible Blender runtime and checking output. "Perfect" is not a valid completion claim without objective criteria and review.

## ARIA's own analysis loop

1. Intake: classify source and access rights.
2. Parse: extract modality-specific evidence with anchors.
3. Plan: identify questions and analysis tasks.
4. Analyze: use a capable model/tool adapter; record model and version.
5. Produce: generate original explanations, code, diagrams, or 3D artifacts.
6. Verify: run tests, compare against held-out checks, render previews, and inspect results.
7. Report: show sources, evidence, limitations, confidence, and unresolved issues.
8. Learn: only after rights and quality review, create a candidate learning record. No automatic weight updates from arbitrary URLs or uploads.

The current randomly initialized ARIA Transformer is not yet capable of carrying out this full loop by itself. Initially, this must be a modular system that orchestrates suitable parsers, models, and tools; ARIA's own reasoning model can be integrated as it becomes capable and passes evaluations.

## Blender deliverable quality gates

For an animation request, require:
- Written scene specification and storyboard.
- Correct geometry, scale assumptions, object names, and hierarchy.
- Materials, lighting, camera, and composition.
- Timeline, frame rate, keyframes, interpolation, and motion constraints.
- Reproducible Blender Python script and project file when supported.
- Test render or preview, error log, and visual review.
- Explicit list of approximations and remaining defects.

A video lesson about Blender is not automatically permission to reproduce its exact copyrighted scene or assets. Create original work from general concepts or assets with compatible rights.

## Evaluation

Build a held-out benchmark across:
- Web page and document extraction.
- Video question answering grounded in timestamps.
- Speech/text and visual alignment.
- Code explanation, generation, debugging, and tests.
- Blender scene inspection and script generation.
- Animation continuity and render validation.
- Access-control correctness, provenance, privacy, and refusal to fabricate.

Measure extraction accuracy, answer grounding, test pass rate, render success, and human review scores. Track failures; do not replace them with optimistic summaries.

## Phased implementation

1. Source registry and connector interface.
2. Safe HTTP/document adapters with explicit status reporting.
3. Local file metadata and PDF/document extraction.
4. Timestamped video frame/audio pipeline.
5. Sandboxed code analysis and execution.
6. Blender project inspection and deterministic script generation.
7. Multimodal orchestration and held-out evaluation.
8. Carefully reviewed learning-record pipeline and optional training.

The current repository contains only an early text-model prototype and partial experimental vision work. Each milestone must be implemented and tested before describing it as available.
