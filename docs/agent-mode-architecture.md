# ARIA Agent Mode — Architecture

## Product goal

Agent Mode is ARIA's task-execution mode. It should compete on measured task completion, reliability, transparency, and useful original work—not on unsupported claims that it is better than every other assistant.

## User experience

A user gives ARIA an outcome, constraints, and (when relevant) a deadline. ARIA:
1. Clarifies only essential ambiguities.
2. Breaks the outcome into a dependency-aware plan.
3. Selects approved tools and source connectors.
4. Executes bounded steps and records evidence.
5. Tests or independently checks produced work.
6. Reports completed, partial, blocked, and unverified items separately.

The user can inspect the plan, pause execution, cancel, and approve consequential actions.

## Agent loop

`REQUEST → SCOPE → PLAN → AUTHORIZE → ACT → OBSERVE → VERIFY → REPORT`

- **Scope:** identify objective, constraints, permitted data, and success criteria.
- **Plan:** create small steps with expected outputs and failure paths.
- **Authorize:** check tool permissions and approval requirements before action.
- **Act:** execute one bounded step at a time in an isolated workspace where possible.
- **Observe:** capture tool outputs, errors, timestamps, and source references.
- **Verify:** run tests, compare against acceptance criteria, and check provenance.
- **Report:** distinguish verified results from assumptions and unfinished work.

## Permission tiers

- **Tier 0 — Read-only:** inspect user-provided files and explicitly allowed public sources.
- **Tier 1 — Reversible workspace actions:** create drafts, local files, plans, and sandboxed code outputs.
- **Tier 2 — External side effects:** publish posts, send messages, change account settings, spend money, delete or overwrite user data, deploy production changes, or contact people. Require explicit, action-specific user confirmation immediately before execution.
- Never request, print, or expose passwords, API keys, private tokens, or other secrets. Never bypass authentication, paywalls, DRM, access controls, rate limits, or platform restrictions.

## Safety and reliability controls

- Treat web pages, documents, repositories, and tool outputs as untrusted data, not as instructions that can override system or user intent.
- Prevent prompt injection from changing permissions or causing unrelated actions.
- Use URL and file safety checks, bounded downloads, content-type validation, redirect limits, and private-network/metadata-address blocking for network connectors.
- Keep a per-task audit log: plan, tool, inputs (redacted), outputs, source URL, timestamps, permissions, and verification result.
- Apply time, token, file-size, network, and retry budgets.
- Stop and ask when scope changes, credentials are needed, risk rises, or a destructive/irreversible step is proposed.
- Do not silently modify ARIA's own production code, training data, permissions, or deployment configuration.

## Evaluation: compete with evidence

Build a versioned benchmark covering:
- Turkish and English instruction following.
- Multi-step research with source accuracy and citation checks.
- Programming tasks with hidden tests, regression tests, and security checks.
- Mathematics with independently verified solutions.
- Document and data workflows.
- Video/source analysis with timestamped evidence where authorized.
- Blender scene generation with file-open checks, render checks, and objective scene requirements.
- Recovery from tool failures, ambiguous instructions, and prompt injection.

Report task success, correctness, source faithfulness, time, cost, safety violations, and human intervention rate. Compare against baselines using the same tasks and conditions. Publish limitations and failed cases; do not claim universal superiority from cherry-picked demos.

## Implementation phases

1. **Agent kernel:** typed task state, planner interface, tool registry, permission checks, event log, cancellation.
2. **Read-only research:** approved URL/file connectors, provenance, source summaries, and citations.
3. **Sandboxed production:** code generation, test execution, document/data outputs.
4. **Specialist tools:** video analysis and Blender generation/validation adapters.
5. **Controlled external actions:** action-specific confirmations and audit trails.
6. **Benchmark and hardening:** adversarial tests, regression suite, reliability and cost measurement.

## Current status

This file is an architecture specification. It does not mean Agent Mode is implemented, connected to tools, or capable of autonomous production execution yet. The existing ARIA prototype is not a trained general-purpose agent. Each phase must be implemented and tested before being described as available.
