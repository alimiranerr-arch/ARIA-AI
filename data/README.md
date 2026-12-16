# ARIA training data

This directory is reserved for datasets used in ARIA experiments.

## Before adding data

- Use text you wrote yourself, public-domain material, or datasets whose license explicitly permits the intended use.
- Keep source URL, dataset version, license URL, reviewer, review date, and language label with every document.
- Language labels are manually reviewed values: `tr`, `en`, or `mixed`; they are not automatic language detection.
- Do not add private conversations, classmates' work, personal information, passwords, or other sensitive data.
- Do not assume that publicly viewable text is automatically licensed for model training.
- Keep training, validation, and test sets separate. Never evaluate on examples the model trained on.

## First experiment format

The preparation script accepts JSONL records with text, language, source, source_url, dataset_version, license, license_url, attribution, training_permission_basis, reviewed_by, review_date, decision="approved", approved_for_training=true, and upstream_sources_reviewed=true. Preserve the author or creator attribution for each source record.

It validates required provenance, HTTPS source/license links, ISO review dates, fixed dataset versions, a written training-permission basis, explicit approval, and a true upstream-source review flag. The manifest preserves those review decisions and records SHA-256 hashes and byte counts for the generated train, validation, and test files. Before training or evaluation, `training/verified_dataset.py` checks the manifest fields, split counts, duplicate document hashes, and exact split-file hashes. These checks confirm the recorded review state and file integrity; they cannot decide whether the license interpretation is legally correct. The manifest also includes document, character, word, and language-label counts. Language counts depend on human-provided labels and are not proof of linguistic quality.

Do not start training until the dataset has been checked for licensing, quality, duplication, and personal information. A tiny sample can verify that the pipeline runs, but it cannot produce a capable assistant.

## Planned next steps

1. Create a documented, legally usable Turkish-English corpus.
2. Review and label each document's language.
3. Split it into train/validation/test files.
4. Inspect the quality manifest and evaluate the corpus manually.
5. Record model configuration, random seed, and experiment results.


The manifest also includes an exact-duplicate report: input record count, unique text count, duplicate record count, and duplicate percentage. Matching trims whitespace at the beginning and end only; it does not detect paraphrases, near-duplicates, or copied passages with edits. A low exact-duplicate percentage is not proof that a corpus is original or high quality.


The quality summary flags documents shorter than 20 characters for manual review. This is a review hint, not an automatic rejection: short utterances can be useful in some training tasks. The threshold is a simple initial heuristic, not a universal quality standard.


For the Tatoeba English/Turkish text export, see [the source rights review and candidate importer instructions](../docs/tatoeba-training-candidates.md). The importer creates unapproved candidates only; it does not approve or train on any line.


## Image-caption training

Image-caption training requires each record to include language, pinned dataset version, HTTPS source and license URLs, attribution, training-permission basis, reviewer, review date, decision=`approved`, `approved_for_training=true`, and `upstream_sources_reviewed=true`. Same-content images and their captions stay in one split; duplicate image-caption rows with conflicting rights metadata are rejected. The opt-in trainer keeps images and captions local, learns ARIA's vision and language weights from random initialization, selects by validation loss, and reports held-out test loss only after training. Before processing each image, training rechecks its content hash and stops if the file changed. Each image file is capped at 50 MB and 50 megapixels. Evaluation defaults to 512 examples per split; set --eval-limit 0 to evaluate every record. The checkpoint stores the number of held-out test records scored. A tiny sample can exercise the code but cannot create useful visual understanding. Install dependencies, then run `python -m training.train_multimodal --metadata data/image_approved.jsonl --dataset-root data/images`. Resume an interrupted run with the same metadata and settings, a higher total step target, and `--resume`, for example `python -m training.train_multimodal --metadata data/image_approved.jsonl --dataset-root data/images --steps 1000 --resume`; generate a raw continuation with `python -m training.generate_multimodal --checkpoint checkpoints/aria-vision-small.pt --image data/images/example.jpg`.
