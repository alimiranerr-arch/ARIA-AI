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
| Image data preparation | Local image-caption metadata validation, content hashing, and splits |
| Voice | Planned; not implemented |
| Android / Windows apps | Planned; not implemented |
| Cloud API and accounts | Planned; not implemented |\n| Provider connectors | GitHub, Google Workspace, and Microsoft Graph API adapters implemented; OAuth callback and secure token storage pending |
| GitHub development agent | REST adapter implemented; GitHub App setup and live authorization pending |
| Tool integrations | Capability roadmap documented; integrations are not yet implemented |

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

The planned GitHub development agent, including repository permissions,
branch/commit/PR workflow, and approval boundaries, is documented in
[`docs/github-agent-architecture.md`](docs/github-agent-architecture.md).

The broader tool and integration roadmap—including web, files, code execution,
vision, image/audio creation, Blender, app builds, documents, browser automation,
connectors, and security controls—is documented in
[`docs/integration-capability-roadmap.md`](docs/integration-capability-roadmap.md).

Security trust boundaries, prompt-injection handling, and context-window management
are specified in [`docs/security-context-boundaries.md`](docs/security-context-boundaries.md).
Low-cost hosting, operations, cost controls, and the server-first revenue
reinvestment policy are specified in
[`docs/hosting-operations-revenue-plan.md`](docs/hosting-operations-revenue-plan.md).
These are architecture and business plans, not deployed production features.


## ARIA subscription plans

The proposed four-tier catalogue (Free, Plus, Pro, Ultra), entitlement rules,
usage-metering categories, and cost safeguards are documented in
[`docs/subscription-plans.md`](docs/subscription-plans.md). This is a product
proposal only: billing and payment collection are not enabled.


## Distribution targets

ARIA is planned for three channels: web, Microsoft Store (Windows), and Google
Play (Android, AAB release with APK builds for testing where appropriate).
Shared account, entitlement, and connector services are described in
[`docs/distribution-platforms.md`](docs/distribution-platforms.md).
This is a release plan, not a claim that the clients or store listings are ready.
