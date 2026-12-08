# ARIA training data

This directory is reserved for datasets used in ARIA experiments.

## Before adding data

- Use text you wrote yourself, public-domain material, or datasets whose license explicitly permits the intended use.
- Keep the source URL, author/creator, license name, and access date in a dataset manifest.
- Do not add private conversations, classmates' work, personal information, passwords, or other sensitive data.
- Do not assume that publicly viewable text is automatically licensed for model training.
- Keep training, validation, and test sets separate. Never evaluate on examples the model trained on.

## First experiment format

For the initial byte-level language-model experiment, the training script expects a UTF-8 plain-text file at `data/train.txt`.

Do not start training until the dataset has been checked for licensing, quality, duplication, and personal information. A tiny sample can verify that the pipeline runs, but it cannot produce a capable assistant.

## Planned next steps

1. Create a documented, legally usable Turkish-English corpus.
2. Split it into train/validation/test files.
3. Add a reproducible dataset manifest and evaluation script.
4. Record model configuration, random seed, and experiment results.
