# ARIA

**ARIA Luna 6.5** is the working name for this experimental Turkish-English AI assistant research project. It is a project/version label, not a claim that a capable model has already been trained. The long-term product goal is an Android and Windows assistant with conversational reasoning, coding support, voice interaction, image understanding, and language-aware personality.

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
| Private local PDF chat | SQLite FTS5 retrieval over the two hash-pinned rights-reviewed PDFs with an already-installed local Ollama model; no chat history or model-weight updates |
| Text evaluation | Held-out next-byte loss; this is not a measure of assistant quality |
| Data preparation | Reviewed text JSONL pipeline with deduplication, document-level splits, and manifest |
| Vision | Randomly initialized image patch encoder prototype |
| Image-text fusion | Experimental architecture that lets text positions attend to image tokens |
| Video understanding | Local-video client and Cloudflare inference prototype; transcribes audio and analyzes up to four sampled frames. Not deployed, not continuous video understanding, and not ARIA-weight training |
| Image data preparation | Local image-caption metadata validation, content hashing, and splits |
| Voice | Planned; not implemented |
| Android / Windows apps | Planned; not implemented |
| Cloud API and accounts | Prototype under `cloudflare/`; not deployed. Hosted GLM/Gemma/Whisper are separate pretrained backends, not ARIA's trained weights |

The local library contains 173 PDFs. The rights audit permits two for retrieval/search and holds 171 pending clearer rights or permission; none of those audit decisions grants model-weight training rights. Detailed audit tables stay with the local library and are not committed here.

## Ask ARIA about the two approved local PDFs

This is local retrieval (RAG), not model training. It indexes only the two hash-pinned PDFs approved for local search, and sends the retrieved excerpts and your question to the Ollama model running on this computer. The other 171 library PDFs remain out of the index. The app keeps the SQLite index in its local `data/` folder and does not upload the PDFs or save chat history.

1. Install [Ollama for Windows](https://ollama.com/download/windows), then download the default local answer model in PowerShell:

   ```powershell
   ollama pull gemma3
   ```

2. From the ARIA-AI repository folder, install the project requirements:

   ```powershell
   python -m pip install -r requirements.txt
   ```

3. Set the library folder path and add the approved Open Logic Project PDF to the local search index. Replace the example path with your library folder:

   ```powershell
   $LibraryRoot = "C:\Path\To\ARIA MEGA EĞİTİM PAKETİ"
   python -m training.local_rag_chat --library-root $LibraryRoot --ingest open-logic-project
   ```

4. The 1891 Dixon dictionary can be added separately after confirming the file contains only the original 1891 text (no later editorial additions):

   ```powershell
   python -m training.local_rag_chat --library-root $LibraryRoot --ingest dixon-idiomatic-english-1891 --confirm-original-1891-only
   ```

5. Ask a question and inspect the printed page/source citations:

   ```powershell
   python -m training.local_rag_chat --question "What is a truth table?"
   ```

If you already created the prebuilt index in the library's `ARIA_PDF_LISANS_DENETIMI/local_rag/` folder, skip the ingestion commands above and point the chat to that database:

```powershell
$LibraryRoot = "C:\Path\To\ARIA MEGA EĞİTİM PAKETİ"
$RagDb = Join-Path $LibraryRoot "ARIA_PDF_LISANS_DENETIMI\local_rag\aria-local-knowledge.sqlite3"
python -m training.local_rag_chat --db $RagDb --question "What is a truth table?"
```

The local RAG helper accepts only loopback Ollama URLs. Its default answer backend is the separately pretrained `gemma3` model; it is not ARIA Luna 6.5's own weights. Ollama downloads the model separately. These two sources are cleared for retrieval/search only, not model-weight training. See [the project name and learning distinction](docs/aria-luna-6.5.md) and the local rights audit in the library folder.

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
- `training/`: text training/evaluation, approved-source ingestion, local-video analysis, and CLI access to the prototype API
- `cloudflare/`: optional free-tier Worker API and D1 full-text retrieval prototype
- `tests/`: automated correctness and data-pipeline tests
- `data/`: local datasets and generated splits; user data is not committed
- `.github/workflows/`: automated test workflow

## Run tests

```bash
python -m pip install -r requirements.txt
python -m pytest
```

## Text training baseline

First prepare a reviewed JSONL corpus as described in `data/README.md`, then run:

```bash
python -m training.prepare_data --input data/approved.jsonl --output-dir data/prepared
python -m training.train --manifest data/prepared/manifest.json
python -m training.evaluate --manifest data/prepared/manifest.json --split test
python -m training.generate --checkpoint checkpoints/aria-small.pt --prompt "Merhaba"
```

If training is interrupted, continue from the latest checkpoint by setting a higher total step target; keep the manifest, seed, batch size, sequence length, and learning rate the same:

```bash
python -m training.train --manifest data/prepared/manifest.json --steps 1000 --resume
```

The best validation checkpoint stays at `checkpoints/aria-small.pt`; resumable optimizer and random-generator state is saved separately at `checkpoints/aria-last.pt`.

`training.generate` loads ARIA's own locally trained checkpoint and produces a raw text continuation. The current byte-level model is not instruction-tuned or retrieval-grounded; its output may be incorrect and is not equivalent to a capable chat assistant.

Training now requires a valid preparation manifest and verifies the exact train, validation, and test file hashes plus each document's recorded human approval and license-review metadata. Evaluation checks the same manifest and refuses a different dataset. These checks verify the files and recorded review fields; a person still has to confirm the source terms actually permit training. Each source record also keeps its attribution. For a Tatoeba English/Turkish text candidate workflow, see [the source rights review and importer guide](docs/tatoeba-training-candidates.md); the importer never approves records automatically.

## Universal source analysis and original 3D production

The target architecture for broad URL/file analysis is documented in [`docs/universal-source-ingestion-architecture.md`](docs/universal-source-ingestion-architecture.md), with connector security requirements in [`docs/source-connector-contract.md`](docs/source-connector-contract.md). The original Blender animation workflow is specified in [`docs/blender-original-animation-pipeline.md`](docs/blender-original-animation-pipeline.md). These are engineering specifications; they are not claims that all connectors, video analysis, or Blender rendering are already implemented.

## Multimodal roadmap

The target architecture for temporal video, audio, and visual-language understanding is documented in [`docs/video-understanding-roadmap.md`](docs/video-understanding-roadmap.md). A limited local-video analysis prototype is staged with the Cloudflare learning API; it transcribes speech and inspects up to four sampled frames per request. It does not continuously understand an entire video or train ARIA's model weights. See [`docs/free-hosting-video-learning.md`](docs/free-hosting-video-learning.md).

## Programming video sources and learning intake

The user-provided programming video links are preserved in [`data/programming_video_sources.json`](data/programming_video_sources.json). The first-stage caption intake tool is documented in [`docs/video-learning-pipeline.md`](docs/video-learning-pipeline.md). A separate local-video helper sends authorized audio segments and timestamped sampled frames to a hosted model, then creates a reviewable lesson. It does not change ARIA's weights. Preserving a link or parsing captions does not mean ARIA has watched, understood, or learned from a video.

## Programming and software engineering

The coverage plan in [`docs/programming-language-coverage-plan.md`](docs/programming-language-coverage-plan.md) defines the language tracks, source-review gates, and held-out mastery benchmarks. It is a curriculum plan, not evidence that ARIA already knows those languages.

## Image data baseline

See `training/prepare_image_data.py` for local image validation and group-safe splits. `training.train_multimodal` provides an opt-in image-caption training loop that requires per-record rights review, trains a small model from random initialization, selects by validation loss, and evaluates the held-out test split once. `training.generate_multimodal` can sample a raw caption continuation from a trained checkpoint. No image dataset or trained vision checkpoint is included; these next-byte metrics do not prove image understanding.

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
5. Add voice, secure cloud inference, and client applications only after the core model has measurable results.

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

The initial Agent Mode foundations are implemented as small, testable components:
- [Agent kernel](aria/agent_kernel.py): task context, bounded event log, cancellation, tool registry, and permission-tier checks.
- [Plan validator](aria/agent_planner.py): validates task steps and dependency graphs, then returns a stable execution order.
- [Planner provider interface](aria/agent_planner_interface.py): model-independent adapter contract; validates proposed plans and restricts them to trusted available tools. No LLM provider is connected yet.
- [Strict plan JSON parser](aria/agent_plan_json.py): converts untrusted model JSON into a validated `TaskPlan`, rejecting duplicate keys, unknown fields, malformed dependencies, invalid UTF-8, and oversized payloads. It does not execute tools.
- [JSON planner adapter](aria/agent_plan_json_provider.py): connects an injected JSON-completion callable to the existing planner interface. It performs no network access and keeps model transport and credentials outside the planner.
- [Local Ollama planner](aria/agent_local_ollama.py): optional standard-library HTTP adapter restricted to loopback addresses, with redirects and environment proxies disabled, request timeout and response-size limits, and strict JSON validation. It requires Ollama and a compatible model to be installed locally; no model is bundled or downloaded by ARIA.
- [Plan executor](aria/agent_executor.py): executes validated steps sequentially, stops on failure, and requires trusted caller approval for external side effects.
- [Agent approval manager](aria/agent_approval.py) and [atomic store backends](aria/agent_approval_store.py): issue short-lived, one-use tokens bound to the exact task, step, tool arguments, and authenticated user. SQLite provides durable single-host storage; in-memory storage remains available for tests. No authenticated app server or production consent UI exists. See [approval security requirements](docs/agent-approval-security.md), the [store contract](docs/agent-approval-store-contract.md), and the [future UI integration contract](docs/agent-approval-ui-contract.md).
- [Control panel contract](docs/agent-control-panel-contract.md): specifies two-way user/ARIA control handoff, pause and emergency stop, action history, and guarded undo/redo. This is a design contract; the UI and runtime controls are not implemented.
- [Kernel tests](tests/test_agent_kernel.py), [planner tests](tests/test_agent_planner.py), [planner interface tests](tests/test_agent_planner_interface.py), [plan JSON parser tests](tests/test_agent_plan_json.py), [JSON planner adapter tests](tests/test_agent_plan_json_provider.py), [local Ollama tests](tests/test_agent_local_ollama.py), and [executor tests](tests/test_agent_executor.py).

These are orchestration primitives, not a complete autonomous agent. Natural-language planning, sandbox isolation, production tool adapters, trusted UI approval integration, and end-to-end evaluation remain future work.


## Workspace platform support

The descriptor-anchored local workspace tools currently require POSIX
`O_DIRECTORY` and `O_NOFOLLOW`. Windows currently fails closed; a native
reparse-point-safe backend is not implemented. See
[`docs/windows-workspace-backend.md`](docs/windows-workspace-backend.md); [`Windows workspace API feasibility review`](docs/windows-workspace-api-review.md)
for the security and testing requirements. CI runs the project test suite on
both Ubuntu and Windows, but a passing Windows CI run does not imply that the
workspace backend is available there.
