# Programming Benchmark v1

**Status:** Benchmark specification only. No benchmark tasks have been approved or run yet.
**Purpose:** Measure ARIA's coding ability by language and skill, without claiming mastery from documentation coverage.

## 1. Benchmark record format

Each task must be stored as one JSON object with these fields:

- `id`: stable unique identifier
- `language`: exact language and version (for example, `python-3.12`)
- `topic`: one of syntax, semantics, standard-library, algorithms, debugging, testing, refactoring, security, performance, interoperability
- `difficulty`: beginner, intermediate, advanced
- `prompt`: task statement
- `starter_code`: optional source code
- `tests`: executable test cases or a separately versioned test-file reference
- `expected_behavior`: concise behavior contract, not a memorized answer
- `source`: provenance URL or original authored source
- `license`: license identifier and evidence URL
- `split`: train, validation, or held_out
- `review_status`: needs_review, approved, rejected

A record missing provenance, license evidence, or an independently authored held-out split must not be used for training or official scoring.

## 2. Per-language coverage

Do not combine all languages into one score. Track each independently:

- Python
- JavaScript
- TypeScript
- Java
- C
- C++
- C#
- Go
- Rust
- Kotlin
- Swift
- PHP
- Ruby
- Dart
- SQL

HTML and CSS should have separate standards-based tasks; they are not general-purpose programming languages and should not be scored as if they were.

## 3. Required task families

For every language, where applicable, include multiple independently authored tasks for:

1. Read and explain code accurately.
2. Implement a function from a behavior contract.
3. Handle edge cases and invalid input.
4. Diagnose a real bug from a failing test.
5. Write meaningful unit tests.
6. Refactor without changing behavior.
7. Use standard-library APIs correctly.
8. Identify and fix a security weakness in a defensive context.
9. Explain complexity and performance trade-offs.
10. Handle version and compatibility differences.

Language-specific tasks must use the correct compiler/interpreter and pinned toolchain version. Do not infer that a language is mastered because a few syntax questions pass.

## 4. Scoring

Report each dimension separately:

- Functional correctness: 40%
- Edge cases and robustness: 15%
- Test quality: 10%
- Explanation and reasoning: 10%
- Security and safe handling: 10%
- Maintainability and readability: 10%
- Version/API accuracy: 5%

A task that does not compile or execute receives no functional-correctness credit. Security-critical failures must be reported separately and cannot be hidden by a high average.

Report:
- number of tasks attempted and passed
- score by language, topic, and difficulty
- compiler/interpreter and version
- exact test-suite revision
- failure examples and known limitations
- confidence interval when the sample size supports one

Never publish a single "knows all languages" badge. A result applies only to the tested language versions and task distribution.

## 5. Evaluation integrity and execution safety

- Keep held-out prompts and tests separate from training data.
- Avoid near-duplicate tasks across training and held-out splits.
- Do not reveal hidden tests to the model or place their answers in training material.
- Execute generated code only in disposable, isolated, resource-limited sandboxes with no secrets, no network by default, and strict time and memory limits.
- Never run untrusted code on a developer workstation or with repository credentials.
- Review dependencies and licenses before using external examples.
- Record toolchain versions and reproduce every benchmark run.

## 6. Current ARIA status

- Programming-language curriculum: documented in `docs/programming-language-coverage-plan.md`.
- Complete Bilişim-folder inventory: not verified.
- Rights-cleared programming corpus: not established.
- Benchmark tasks: not yet authored or approved.
- Per-language benchmark execution: not implemented.
- Programming model training: not performed.
- Language mastery: **not demonstrated**.

## 7. Next gate

Before any programming benchmark is treated as official:

1. Establish the complete source-file inventory.
2. Review rights and provenance for each source.
3. Extract and validate examples with version metadata.
4. Author independent held-out tasks and hidden tests.
5. Implement isolated execution and scoring.
6. Run a baseline and publish per-language results.
7. Only then decide whether a training experiment is justified.
