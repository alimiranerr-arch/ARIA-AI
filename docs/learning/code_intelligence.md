# ARIA Code Intelligence

## Scope

The current implementation is a development foundation, not a connected autonomous
programmer. `aria/code_generation.py` requires an injected `CodeModelAdapter`.
No model provider, desktop runtime, or model weights are silently assumed.

## Current components

- `aria/code_intelligence.py`: bounded, non-executing static inspection.
- `aria/code_generation.py`: adapter-based generation and bounded repair orchestration.
- `aria/sandbox.py`: fail-closed contract for an external isolated execution backend; no host execution is performed.
- `tests/test_code_intelligence.py` and `tests/test_code_generation.py`: unit tests.
- `aria/learning_stage.py`: stage completion gates, including 100% in each
  professional-review category.

## Important parser limitations

- Python uses the standard-library AST parser for syntax validation.
- JavaScript currently receives delimiter/string structural checks only.
  The analyzer returns `valid_syntax=None`; it does not certify JavaScript syntax
  or permit review readiness. A real ECMAScript parser adapter and conformance
  tests are required before that gate can pass.
- A static pass is not a professional quality score. Review scores must be
  supported by evidence and assessed separately.

## Required production architecture

1. A real model adapter connected to ARIA's selected model/runtime.
2. A sandbox executor isolated from the desktop host:
   - non-root execution identity;
   - no network by default;
   - read-only base image and disposable per-task workspace;
   - CPU, memory, process-count, file-size, and wall-clock limits;
   - no host secrets, credentials, home directory, or unrestricted mounts;
   - explicit allowlisted dependencies;
   - process/container teardown after each task.
3. A test runner that records commands, environment image, dependency lock,
   exit status, resource usage, and test output.
4. A repair loop with bounded attempts and immutable before/after artifacts.
5. Human approval before generated code can modify project files, access
   external accounts, or perform irreversible actions.
6. Audit log and rollback for every accepted patch.

## Sandbox integration status

The policy and attestation contract is implemented and unit-tested, but no concrete container/VM backend is connected. It is not safe to execute code until a trusted backend enforces and attests the declared isolation controls. The fake backend in tests validates the contract only; it is not a security boundary.

## Current non-goals

- Submitted or generated code is not executed by these modules.
- No automatic model-weight update occurs.
- No source is committed to `main` by the learning engine.
- No stage is complete merely because metadata exists or code parses.

## Acceptance gates

A language stage must independently pass its required video-ingestion evidence,
language assessment, independent coding tasks, automated tests, and professional
review. Each of the five professional-review categories must score exactly 100%.
A missing parser, missing test run, or missing evidence is a blocker, not a
percentage that can be rounded up.
