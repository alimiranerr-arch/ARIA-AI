# ARIA

ARIA is an experimental Turkish-English AI assistant research project. The long-term product goal is an Android and Windows assistant with conversational reasoning, coding support, voice interaction, image understanding, and language-aware personality.

## Principles

- Develop and document an original small model initialized from random weights.
- Keep the system modular: language model, tokenizer, vision, voice, tools, and personality.
- Treat capability targets as goals, not measured performance.
- Use only data and assets whose licenses and terms permit the intended training use.
- Never commit API keys, passwords, private user data, or datasets that are not approved for redistribution.
- Do not store user conversations or use them for training by default.

## Current research status

This repository is an early research scaffold, not a finished assistant. No capable ARIA model has been trained yet, and no approved training corpus is included.

| Area | Current state |
|---|---|
| Text model | Small decoder-only Transformer prototype in PyTorch |
| Tokenizer | UTF-8 byte-level baseline; not yet an efficient Turkish-English subword tokenizer |
| Text generation | Basic autoregressive sampler |
| Text evaluation | Held-out next-byte loss; this is not a measure of assistant quality |
| Data preparation | Reviewed text JSONL pipeline with deduplication, document-level splits, and manifest |
| Vision | Randomly initialized image patch encoder prototype |
| Image-text fusion | Experimental architecture that lets text positions attend to image tokens |
| Video pipeline | Local media preprocessing plus an evidence-grounded, provider-neutral analysis contract; no bundled ASR or vision model, so semantic analysis is not available by default |
| Image data preparation | Local image-caption metadata validation, content hashing, and splits |
| Voice | Local WAV transcription bridge with transcript confirmation; live microphone capture and voice UI are not implemented |
| Android / Windows apps | Planned; not implemented |
| Cloud API and accounts | Planned; not implemented |

## Architecture direction

The intended high-level system is:

1. Android or Windows client.
2. Secure ARIA API for authentication, permissions, and requests.
3. Shared model service for text and multimodal inference.
4. Separate, optional services for voice input/output and approved tools.
5. Minimal account and settings storage, with explicit controls for any conversation history.

API keys and privileged credentials must stay on the server, never inside a distributed client app.

## Repository layout

- `aria/`: model, tokenizer, generation, vision, and multimodal prototypes
- `training/`: text training/evaluation and reviewed dataset preparation
- `tests/`: automated correctness and data-pipeline tests
- `data/`: local datasets and generated splits; user data is not committed
- `.github/workflows/`: automated test workflow

## Run tests

```bash
python -m pip install -r requirements.txt
python -m pytest
```

## Text training baseline

Prepare a UTF-8 plain-text file at `data/train.txt`, then run:

```bash
python -m training.train --data data/train.txt
```

For curated text metadata, see `data/README.md` and `training/prepare_data.py`. The preparation script checks that records are marked as reviewed; it cannot determine whether a source's license legally permits model training. A person must verify the source terms before marking data approved.

## Universal source analysis and original 3D production

The target architecture for broad URL/file analysis is documented in [`docs/universal-source-ingestion-architecture.md`](docs/universal-source-ingestion-architecture.md), with connector security requirements in [`docs/source-connector-contract.md`](docs/source-connector-contract.md). The original Blender animation workflow is specified in [`docs/blender-original-animation-pipeline.md`](docs/blender-original-animation-pipeline.md). These are engineering specifications; they are not claims that all connectors, video analysis, or Blender rendering are already implemented.

## Verified research foundation

The workspace-scoped research knowledge store is implemented in [`aria/agent_research.py`](aria/agent_research.py). An optional Brave Search adapter is available in [`aria/agent_research_provider.py`](aria/agent_research_provider.py); it is disabled unless `BRAVE_SEARCH_API_KEY` is configured. Web searches require explicit external-action approval and store results as unverified findings. Scheduled monitoring, independent source corroboration, and model-weight training are not implemented. See [`docs/research-knowledge-store.md`](docs/research-knowledge-store.md).

## Multimodal roadmap

The target architecture for temporal video, audio, and visual-language understanding is documented in [`docs/video-understanding-roadmap.md`](docs/video-understanding-roadmap.md). This is a design roadmap, not an implemented feature.

## Programming video sources and learning intake

The user-provided programming video links are preserved in [`data/programming_video_sources.json`](data/programming_video_sources.json). The current first-stage caption intake tool and its limitations are documented in [`docs/video-learning-pipeline.md`](docs/video-learning-pipeline.md). Preserving a link or parsing authorized captions does not mean ARIA has watched, understood, or learned from a video.

The experimental Blender video-analysis pipeline is documented in [`docs/blender-video-understanding.md`](docs/blender-video-understanding.md). Its evidence-linked prototypes include scene-aware frame sampling, optional local OCR/ASR, Geometry Nodes snapshots, viewport-outcome observations, candidate cross-video workflow comparisons, and human-reviewable Blender procedure drafts. These are not yet validated against a representative Blender tutorial benchmark; candidate similarity is not proof of semantic equivalence, and video analysis does not train model weights.

## Programming and software engineering

The coverage plan in [`docs/programming-language-coverage-plan.md`](docs/programming-language-coverage-plan.md) defines the language tracks, source-review gates, and held-out mastery benchmarks. It is a curriculum plan, not evidence that ARIA already knows those languages.

## Image data baseline

See `training/prepare_image_data.py` for the image-caption metadata format and local-file checks. The vision encoder and image-text fusion module are architectural experiments only. They have not been trained to recognize images, and the repository does not yet contain a multimodal training loop.

## Important limitations

- A small model trained on a small dataset will not match a large general-purpose assistant.
- Byte-level tokenization is a simple starting point and can be inefficient for Turkish and English.
- Passing shape and gradient tests proves basic code behavior, not useful language or visual understanding.
- Training requires a sufficiently large, carefully reviewed dataset and suitable compute. GitHub Actions is used for code tests, not serious model training.
- Publicly accessible content is not automatically licensed for AI training or redistribution.

## Next milestones

1. Finish and verify the current automated test suite.
2. Document and benchmark the text baseline on a reviewed held-out dataset.
3. Design an efficient Turkish-English tokenizer and compare it experimentally.
4. Build a real image-caption data loader and multimodal training/evaluation loop.
5. Add live microphone capture, secure cloud inference, and client applications only after the core model has measurable results.

## Tokenizer efficiency baseline

Run `python -m training.benchmark_tokenizer --text-file path/to/sample.txt`
to measure the current byte tokenizer's sequence length on a UTF-8 sample.
The report includes characters, UTF-8 bytes, token count, and simple ratios.
Use the same reviewed sample when comparing a future Turkish-English subword
tokenizer. Do not include private or unlicensed text. These metrics measure
sequence length only; they do not measure tokenization quality or model ability.

For a fair future comparison—including language-separated reporting,
held-out evaluation rules, and quality checks—see
[`docs/tokenizer-evaluation.md`](docs/tokenizer-evaluation.md).


## Agent Mode foundations

The optional local composition root is [`aria/agent_runtime.py`](aria/agent_runtime.py). It wires an injected planner to the kernel and can enable video analysis, local Faster-Whisper transcription, and Tesseract OCR when the corresponding local models/tools are already installed. See [`docs/agent-runtime-composition.md`](docs/agent-runtime-composition.md). This does not provide microphone capture, a client UI, or model downloads.

The initial Agent Mode foundations are implemented as small, testable components:
- [Agent kernel](aria/agent_kernel.py): task context, bounded event log, cancellation, tool registry, and permission-tier checks.
- [Plan validator](aria/agent_planner.py): validates task steps and dependency graphs, then returns a stable execution order.
- [Planner provider interface](aria/agent_planner_interface.py): model-independent adapter contract; validates proposed plans and restricts them to trusted available tools. No LLM provider is connected yet.
- [Strict plan JSON parser](aria/agent_plan_json.py): converts untrusted model JSON into a validated `TaskPlan`, rejecting duplicate keys, unknown fields, malformed dependencies, invalid UTF-8, and oversized payloads. It does not execute tools.
- [JSON planner adapter](aria/agent_plan_json_provider.py): connects an injected JSON-completion callable to the existing planner interface. It performs no network access and keeps model transport and credentials outside the planner.
- [Local Ollama planner](aria/agent_local_ollama.py): optional standard-library HTTP adapter restricted to loopback addresses, with redirects and environment proxies disabled, request timeout and response-size limits, and strict JSON validation. It requires Ollama and a compatible model to be installed locally; no model is bundled or downloaded by ARIA.
- [Plan executor](aria/agent_executor.py): executes validated steps sequentially, stops on failure, and requires trusted caller approval for external side effects.
- [Agent approval manager](aria/agent_approval.py) and [atomic store backends](aria/agent_approval_store.py): issue short-lived, one-use tokens bound to the exact task, step, tool arguments, and authenticated user. SQLite provides durable single-host storage; in-memory storage remains available for tests. No authenticated app server or production consent UI exists. See [approval security requirements](docs/agent-approval-security.md), the [store contract](docs/agent-approval-store-contract.md), and the [future UI integration contract](docs/agent-approval-ui-contract.md).
- [Control state](aria/agent_control.py) and [executor integration](aria/agent_executor.py): enforce user/ARIA ownership, pause, emergency-stop state, and cooperative cancellation of active tools that provide a cancellation hook. The executor records plan and step lifecycle events.
- [Action journal](aria/agent_action_journal.py): process-local guarded undo/redo callbacks with reversibility classes. It is not yet connected to the executor or durable storage.
- [Workspace tools](aria/agent_workspace.py): bounded POSIX-only file listing, reading, creation, and SHA-256-guarded replacement; Windows remains fail-closed pending the native handle-relative backend specified in [the Windows workspace security design](docs/windows-workspace-security-design.md).
- [Browser tools](aria/agent_browser.py): prototype allowlisted HTTPS navigation, read-only form-field inspection without reading entered values, and approval-gated interactions. Sensitive/financial fields are blocked; nickname/player-name and basic identity fields trigger a user-choice prompt before filling. A hostname allowlist alone does not prevent DNS rebinding/SSRF; production use requires the controlled egress boundary in [the browser security review](docs/agent-browser-security-review.md).
- [Python code inspection](aria/agent_code_review.py): bounded, read-only AST parsing for syntax, imports, definitions, and advisory risky-operation warnings. It never executes supplied code and is not a sandbox.
- [Video pipeline](aria/agent_video_pipeline.py): composes local FFmpeg intake, optional timestamped ASR, and Blender analysis into the workspace-scoped `video.analyze_file` tool. [Video tools](aria/agent_video.py) provide bounded local ffprobe metadata inspection, uniform plus scene-change-aware timestamped frame sampling, and mono WAV extraction through FFmpeg. [Audio adapter](aria/agent_audio.py) validates local PCM WAV files and can call an explicitly injected trusted transcription provider. [Offline Faster-Whisper adapter](aria/agent_whisper_local.py) can use a model directory already installed on the machine; ARIA does not download model weights. [Video OCR](aria/agent_video_ocr.py) optionally runs local Tesseract on extracted JPEG frames and returns timestamped word boxes and confidence values; Tesseract and its language packs must already be installed. [Video analysis contract](aria/agent_video_analysis.py) validates timestamped observations tied to frame/transcript/OCR evidence and registers the workspace-scoped `video.analyze_blender` Agent tool. [Ollama local video provider](aria/agent_ollama_video.py) can send bounded JPEG frame batches to an explicitly installed loopback vision model and answer questions from its validated event ledger with event citations; it is not bundled and has not yet been end-to-end validated. The [Blender-first video plan](docs/blender-video-understanding.md) defines the target workflow. These are foundations, not a verified production video analyzer.
- [Control panel contract](docs/agent-control-panel-contract.md): specifies the future authenticated UI and remaining integration/release gates. The visual panel is not implemented.
- [Kernel tests](tests/test_agent_kernel.py), [planner tests](tests/test_agent_planner.py), [planner interface tests](tests/test_agent_planner_interface.py), [plan JSON parser tests](tests/test_agent_plan_json.py), [JSON planner adapter tests](tests/test_agent_plan_json_provider.py), [local Ollama tests](tests/test_agent_local_ollama.py), and [executor tests](tests/test_agent_executor.py).

These are still an Agent Mode foundation, not a complete autonomous agent. A capable model planner is not connected by default; no safe code-execution sandbox, interactive browser controls, desktop control, authenticated UI, or end-to-end multimodal analyzer is implemented. Review the linked contracts and current limitations before describing any capability as available.


## Workspace platform support

The descriptor-anchored local workspace tools currently require POSIX
`O_DIRECTORY` and `O_NOFOLLOW`. Windows currently fails closed; a native
reparse-point-safe backend is not implemented. See
[`docs/windows-workspace-backend.md`](docs/windows-workspace-backend.md); [`Windows workspace API feasibility review`](docs/windows-workspace-api-review.md)
for the security and testing requirements. CI runs the project test suite on
both Ubuntu and Windows, but a passing Windows CI run does not imply that the
workspace backend is available there.
