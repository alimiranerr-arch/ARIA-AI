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

## Current implementation snapshot

The repository now has a bounded orchestration kernel, strict plan validation/JSON parsing, a local Ollama planner adapter, sequential execution, one-use external-action approvals, ownership/pause/emergency-stop integration, cooperative cancellation hooks, and per-step lifecycle events.

Additional tool foundations now exist:
- **Browser:** allowlisted HTTPS navigation and page-text/link extraction through an injected Playwright page. Form inspection reads field metadata only, never entered values. Financial, credential, contact, address, and other sensitive fields are blocked from filling. Nickname/player-name and basic identity fields prompt the user to choose who fills them; any ARIA fill still requires fresh, action-specific EXTERNAL approval.
- **Workspace:** POSIX-only bounded file read/list/create and SHA-256-guarded replacement. The implementation fails closed on Windows. The required native Windows handle-relative security design is documented in `docs/windows-workspace-security-design.md`; no weaker path-based fallback is permitted.
- **Video/audio:** local ffprobe metadata checks, timestamped frame extraction, and mono WAV extraction through FFmpeg. `aria/agent_audio.py` validates bounded local PCM WAV files and supports an explicitly injected trusted transcription callable. No speech model is bundled and semantic video understanding is not implemented.
- **Code inspection:** bounded Python AST parsing reports syntax, imports, definitions, and advisory risky-operation patterns. It never executes code and is not a sandbox.
- **Undo/redo:** a process-local callback journal exists, but it is not yet integrated with the executor or durable storage.

Still missing for a user-facing Agent Mode:
- a capable model planner configured and connected in the actual app;
- a safe, isolated code-execution/test sandbox;
- authenticated application API and the approved visual control panel;
- interactive browser actions with action-specific approval;
- native Windows workspace support and desktop-control adapters;
- audio transcription, trained multimodal video reasoning, and end-to-end evaluation.

The current ARIA Transformer remains an experimental randomly initialized prototype, not a capable general-purpose model. Tool adapters require explicit trusted setup. Do not describe a capability as complete until it runs end-to-end and passes the final acceptance suite.


## Video learning tool in AgentRunner

The video pipeline is optional and is not silently created. Application code
must explicitly construct a `BlenderVideoPipeline` (for example with
`BlenderVideoPipeline.with_local_ollama(intake, model="...")`) and pass it as
`video_pipeline=` to `AgentRunner`. The runner registers its
workspace-scoped `video.analyze_file` tool before the first planning request,
so the planner allowlist can include it. The runner also passes a bounded
planner tool catalog containing each registered tool's name, permission tier,
description, argument names, and required argument names. This gives a capable
planner enough interface guidance to form better tool calls; it does not expose
handlers, grant permissions, or bypass kernel argument validation. Use a
user-authorized local video path,
a workspace-relative output directory, and choose `domain="programming"` or
`domain="blender"`. The model must already be installed in the local Ollama
instance; this wiring does not install models, obtain video rights, or analyze
anything until the registered tool is actually invoked.
