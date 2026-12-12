# ARIA Skill Benchmark

This benchmark evaluates reviewed task answers separately from next-byte language-model loss.

## Domains
- `programming`: concepts, code reading, debugging explanations, APIs, and project structure.
- `blender`: interface concepts, modeling workflows, modifiers, materials, lighting, and scene organization.

## JSONL case format
Every case must be reviewed by a human and explicitly approved before it is included:
- `task_id`: unique stable ID.
- `domain`: `programming` or `blender`.
- `skill`: narrow skill name.
- `prompt`: task shown to ARIA.
- `grader`: `exact_match`, `required_terms`, or `manual_rubric`.
- `review_status`: `accepted`.
- `benchmark_approved`: `true`.

For `exact_match`, include `expected_answer`.
For `required_terms`, include `required_terms` as a list. This is only a shallow coverage check and must not be treated as proof of correctness.
For `manual_rubric`, include `rubric` as a list of objects with `criterion` and positive `max_score`.

## Prediction JSONL format
One row per task: `{"task_id":"...","answer":"..."}`.
Manual rubric predictions may additionally include `manual_rubric_scores`, keyed by criterion, but those scores must come from a human reviewer, not ARIA itself.

## Run
```bash
python -m training.skill_benchmark --benchmark data/benchmark/approved_cases.jsonl --predictions data/benchmark/aria_answers.jsonl --output-json reports/skill-benchmark.json
```

No benchmark dataset is bundled or fabricated here. Add independently reviewed cases before using the runner. The evaluator never executes generated code or launches Blender. Review code in a disposable sandbox and Blender artifacts visually through a separate process.

## Export source-linked candidate drafts

After accepted video knowledge records exist, export candidate metadata for human
review:

```bash
python -m training.benchmark_candidate_export \
  --database .aria/knowledge/video_knowledge.sqlite3 \
  --output data/benchmark/candidate_drafts.jsonl
```

Optionally restrict the export to one domain with `--domain programming` or
`--domain blender`. The exporter reads the SQLite database in read-only mode
and includes only records whose knowledge review status is `accepted`.
Every exported row remains `needs_review` with
`benchmark_approved: false`. These rows are intentionally not valid input to
the benchmark scorer. A human must verify the cited source segment, write the
actual learner prompt, independently author/check an answer key or rubric,
choose a grader, and explicitly approve a separate benchmark case. No expected
answer or rubric is invented by the exporter, and this process does not update
model weights or grant training rights.

