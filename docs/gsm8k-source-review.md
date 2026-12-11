# GSM8K Dataset — Source Review

**Review status:** Metadata and upstream license checked; candidate for a controlled math experiment.  
**Training status:** Not downloaded, not added to the training corpus, and not trained on.  
**Review date:** 2026-12-11

## 1. Source identity

- Dataset: Grade School Math 8K (GSM8K)
- Upstream repository: https://github.com/openai/grade-school-math
- Dataset card: https://huggingface.co/datasets/openai/gsm8k
- Paper: https://arxiv.org/abs/2110.14168
- Citation: Cobbe et al., *Training Verifiers to Solve Math Word Problems* (2021).
- Language: English (monolingual).
- Size: approximately 8.5K grade-school word problems.
- Task: multi-step arithmetic and early-algebra word problems.

The upstream repository was archived on 2026-04-08. Treat it as a fixed research source, not an actively maintained dataset.

## 2. License and attribution

The upstream repository's LICENSE file and the Hugging Face dataset card identify the dataset as MIT licensed. The upstream notice identifies copyright as © 2021 OpenAI.

If ARIA uses or redistributes the dataset, retain the MIT copyright and permission notice and include the license text with any distributed copy or substantial portion. Keep this source review and a pinned upstream revision with the dataset manifest.

This is a source-level review, not legal advice or a guarantee that every downstream mirror has preserved provenance correctly. Prefer the original upstream repository and verify the exact revision and license file at the time of acquisition.

## 3. Dataset structure

The upstream release contains:
- train.jsonl: approximately 7,473 training examples.
- test.jsonl: approximately 1,319 held-out test examples.
- A separate Socratic-format variant is also published.

Each example contains a natural-language question and a multi-step answer. Answers may include calculation annotations and a final answer marker.

## 4. Appropriate ARIA use

Potential uses:
1. A small English mathematical word-problem training experiment using only the upstream training split.
2. A held-out evaluation using the test split, kept completely outside training and tuning.
3. Error analysis for arithmetic, operation ordering, reading comprehension, and multi-step solution quality.

Do not translate the English items and describe the translations as original Turkish data. Any translated or rewritten material needs its own provenance and review record.

## 5. Limitations

- English only; it does not provide Turkish-language coverage.
- Focuses on grade-school arithmetic and early algebra, not advanced mathematics.
- The dataset card notes that a small fraction of examples may contain ambiguity or errors; sampled quality checks remain necessary.
- High benchmark performance would not prove broad mathematical competence.
- The Socratic variant is a different answer format and should be evaluated separately.

## 6. Data handling decision

**Current decision: candidate source; controlled use may proceed after revision pinning and ingestion checks.**

Before any training run:
- Pin the exact upstream commit/revision and record its license-file hash.
- Download only the required training split.
- Keep the official test split sealed for evaluation.
- Preserve attribution and license notices.
- Run schema, duplicate, language, and quality checks.
- Record the source URL, revision, dataset version, license, review date, and approval basis in the dataset manifest.

No GSM8K examples are included in this repository by this document. No model training or automatic learning is triggered by adding this review.

## 7. References

- Upstream repository and dataset description: https://github.com/openai/grade-school-math
- Upstream license: https://github.com/openai/grade-school-math/blob/master/LICENSE
- Dataset card and split metadata: https://huggingface.co/datasets/openai/gsm8k
- Research paper: https://arxiv.org/abs/2110.14168
