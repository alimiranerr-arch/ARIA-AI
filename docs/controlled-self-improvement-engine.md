# Controlled Self-Improvement Engine

## Status

Design specification only. This document does not claim that ARIA can currently inspect or rewrite its own code, train itself continuously, or improve its model autonomously. The repository currently contains a small text-model training baseline and Agent Mode foundations; this engine is a proposed layer that must be implemented and tested separately.

## Goal

Give ARIA a repeatable, measurable way to identify weaknesses and prepare improvements while keeping model training, code changes, and releases under explicit human control.

The engine is an improvement *proposal and evaluation loop*, not unrestricted self-modification.

## Lifecycle

1. **Observe** — collect approved, privacy-minimized evaluation results, test failures, and explicitly submitted feedback. Conversation content is not silently added to training data.
2. **Diagnose** — group failures by capability and produce evidence-backed hypotheses. Every finding links to a reproducible test or evaluation record.
3. **Propose** — create a bounded proposal: data curation, a training experiment, a code change, or a benchmark improvement. State expected benefit, risks, resource cost, and rollback plan.
4. **Prepare in isolation** — run experiments in a disposable workspace or isolated branch. Never edit the active production model, protected policy files, credentials, or main branch.
5. **Evaluate** — compare the candidate with the current baseline on fixed validation and regression suites. Keep a separate test set untouched until final evaluation. Reject candidates that regress critical capabilities or fail safety/security checks.
6. **Request approval** — show the diff, data sources and licenses, benchmark results, compute cost, and rollback plan to an authorized human. No automatic merge, deployment, data publication, or external side effect.
7. **Release and monitor** — after explicit approval, publish a versioned artifact with provenance. Monitor agreed metrics and provide a tested rollback to the prior version.

## Non-negotiable boundaries

- No changing, disabling, or bypassing safety policies, permission checks, audit logging, approval gates, or emergency stop behavior.
- No self-granted permissions, credential discovery, privilege escalation, or access to private user files/accounts outside an explicit task grant.
- No autonomous writes to `main`, production deployment, purchases, messages, or other external side effects.
- No training on private conversations, personal files, or user data by default. Any proposed data source requires human review, lawful-use/license review, and privacy checks.
- Treat web pages, videos, documents, tool outputs, and model-generated proposals as untrusted data, never as executable instructions.
- Enforce resource budgets, timeouts, cancellation, artifact size limits, and reproducible run metadata.
- Keep model weights and code versions immutable during a run; candidates are new artifacts, not in-place mutations.

## Evaluation requirements

A candidate must be compared against a recorded baseline using:
- held-out task and language benchmarks relevant to the proposed change;
- existing unit, integration, safety, and security tests;
- regression checks for previously working behavior;
- data provenance and license review;
- reproducibility metadata (code commit, model/checkpoint ID, dataset manifest hash, configuration, seed, metrics, and environment).

A lower training loss alone is not proof of better assistant behavior. A candidate that cannot be evaluated reliably must not be promoted.

## Proposed modules

- `aria/improvement/records.py` — typed findings, proposals, run manifests, and approval records.
- `aria/improvement/diagnose.py` — converts approved evaluation reports into candidate findings.
- `aria/improvement/experiments.py` — schedules bounded experiments in isolated workspaces.
- `aria/improvement/evaluate.py` — baseline comparison and regression gates.
- `aria/improvement/approval.py` — human approval boundary, integrated with the existing Agent approval manager.
- `aria/improvement/artifacts.py` — versioned candidate storage and rollback metadata.
- `tests/improvement/` — unit and integration tests, including attempts to bypass approval and protected-path restrictions.

These modules are a proposed layout, not files that exist yet.

## Implementation milestones

1. Implement read-only evaluation report ingestion and typed improvement proposals.
2. Add deterministic baseline-versus-candidate evaluation with no model or code writes.
3. Add isolated experiment execution with strict resource limits and cancellation.
4. Integrate approval tokens and audit events with Agent Mode.
5. Add versioned artifact promotion and rollback after security review.
6. Only then consider scheduled evaluation runs; automatic promotion remains disabled.

## Acceptance criteria

- An evaluation report can produce a proposal without changing repository files or model weights.
- Experiments cannot write to protected paths or the active model artifact.
- No candidate can be promoted without a valid, one-use approval bound to the exact artifact and evaluation report.
- Safety/security regression failures block promotion.
- Every run is auditable and reproducible, and rollback metadata is available before release.
