# Turkish Mathematics Sources — Initial Review

**Review date:** 2026-12-11  
**Purpose:** Identify small, rights-aware Turkish mathematics candidates for ARIA.  
**Important:** This is a source review, not a training run. No dataset has been downloaded or approved for training by this document.

## 1. Strongest small candidate: Bilge-Tiny-MathQs

- Publisher/account: BILGEM-AI (dataset page identifies TÜBİTAK BİLGEM).
- Dataset: https://huggingface.co/datasets/BILGEM-AI/Bilge-Tiny-MathQs
- Dataset card: https://huggingface.co/datasets/BILGEM-AI/Bilge-Tiny-MathQs/blob/main/README.md
- Language: Turkish.
- Size: 310 examples.
- Stated coverage: upper-primary and lower-secondary mathematics.
- Format: JSONL with `problem`, `solution`, and `answer`.
- Stated origin: synthetically generated using `google/gemma-4-31B-it`.
- Declared dataset license: Apache-2.0.

### Assessment

This is a promising first inspection candidate because it is small, Turkish, and aimed at the relevant school levels. Its declared license is permissive, but ARIA must preserve the Apache-2.0 notice and verify the exact repository revision and license file before redistributing any copy.

Because examples are synthetic/model-generated, do not assume every solution is mathematically correct. Manually verify all 310 items (or a documented sample before a limited experiment), check for ambiguous wording, and independently recompute answers. Keep the source model and generation provenance in the manifest.

**Decision:** Candidate for manual quality review; not yet training-approved.

## 2. Turkish GSM8K translations: useful comparison, not independent data

Potential mirrors:
- https://huggingface.co/datasets/Yigit-Karaman/GSM8K-TR-Gold
- https://huggingface.co/datasets/malhajar/gsm8k-tr

The inspected GSM8K-TR-Gold card declares MIT and reports 7,473 train and 1,319 test items, matching the original GSM8K split counts. Its card describes the questions as LLM-translated from the original GSM8K. Examples retain US contexts such as dollars, feet, and miles in places.

### Assessment

- This is a translation of the English GSM8K source, not a new independent benchmark.
- Translation may introduce awkward Turkish and preserve unfamiliar cultural contexts or units.
- Do not combine original GSM8K and its Turkish translation across train/test in a way that leaks the same underlying problem into evaluation.
- Verify the exact upstream revision, translation provenance, and license notices before use.

**Decision:** Candidate for Turkish-language evaluation/translation-quality inspection only; do not count it as independent mathematical coverage.

## 3. Turkish Math Word Problem Corpora (academic research)

- Repository page: https://tulap.cmpe.bogazici.edu.tr/items/6d37194e-de13-4d7d-98ee-44ff60ec179b
- Code and files: https://github.com/esingedik/Turkish-MWP-Corpora-and-Code
- Publication: Gedik and Güngör, “Solving Turkish math word problems by sequence-to-sequence encoder-decoder models” (2023).

The repository description reports:
- A combined MAWPS/ASDiv-A/SVAMP Turkish corpus with 4,163 examples (3,301 train and 862 development).
- A Turkish MathQA subset with 19,555 examples (15,651 train and 3,904 development).

### Assessment

This is academically relevant and offers equations and answers, but the repository landing page inspected for this review did not clearly state a dataset redistribution/training license. The source material is translated/combined from other benchmarks, so upstream licenses and attribution also need review.

**Decision:** Do not ingest or train on it until the authors/repository provide clear permission and upstream license compatibility is checked.

## 4. Quality and evaluation rules for ARIA

For any Turkish mathematics candidate:
1. Keep source, revision, license, attribution, and provenance with every record.
2. Separate training, validation, and test by underlying problem identity, not merely by translated text.
3. Independently recompute numeric answers and inspect solution steps.
4. Check Turkish grammar, decimal separators, currency, units, and local context.
5. Tag grade level and topic only after review.
6. Preserve rejected/uncertain examples outside the approved training set.
7. Never treat a dataset card's license label as a substitute for checking the actual files, upstream rights, and notices.

## 5. Current decision summary

| Source | Size | Usefulness | Current status |
|---|---:|---|---|
| Bilge-Tiny-MathQs | 310 | Turkish, school-level, small and inspectable | Manual quality review candidate |
| GSM8K-TR-Gold | 8,792 split examples | Turkish rendering of GSM8K | Translation/evaluation candidate; not independent |
| Turkish MWP Corpora | 4,163 + 19,555 | Academic word-problem corpora | Hold pending clear license/permission |

No examples from these sources are included in ARIA's training data by this document. No model has been trained or updated.
