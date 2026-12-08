# ARIA

ARIA is an experimental Turkish-English AI assistant project.

## Project principles

- Build and document our own small language model from random initialization.
- Keep the system modular: language model, tokenizer, voice, vision, tools, and personality.
- Treat capability percentages as goals, not measured performance.
- Use only datasets and assets whose licenses permit the intended use.
- Never commit API keys, passwords, private data, or unlicensed datasets.

## First milestone

Create a small decoder-only Transformer in PyTorch, a byte-level tokenizer baseline, and a reproducible training/evaluation loop.

## Current status

This repository contains the initial research scaffold. It is not yet a capable conversational assistant.

## Layout

- `aria/`: model and tokenizer implementation
- `training/`: training entry point
- `tests/`: basic correctness tests
- `data/`: local training text (not committed)

## Run tests

```bash
python -m pip install -r requirements.txt
python -m pytest
```

## Train

Prepare a UTF-8 plain-text file at `data/train.txt`, then run:

```bash
python -m training.train --data data/train.txt
```

Training from scratch requires a sufficiently large, legally usable dataset and compute. A tiny sample is only useful for checking that the pipeline runs; it will not create a useful general-purpose assistant.
