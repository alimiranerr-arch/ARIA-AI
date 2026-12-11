# Agent Control Panel: Handoff, Stop, Undo, and Redo

## Current implementation status

The repository contains these tested building blocks (the final feature-batch validation is still pending):

- `aria/agent_control.py`: in-process USER/ARIA ownership, pause/resume, latched emergency stop, and cancellation state.
- `aria/agent_executor.py`: checks ownership/state before each planned step and records plan/step lifecycle events.
- `AgentExecutor.emergency_stop(context)`: latches the control emergency stop and calls `TaskContext.cancel()`. The task cancellation mechanism invokes registered tool `cancel_handler` callbacks. This is cooperative cancellation: a tool adapter must implement a cancellation hook; it is not a universal force-kill.
- `aria/agent_action_journal.py`: bounded process-local undo/redo callbacks with reversibility classes and stale-redo invalidation.

The action journal is not yet connected to the executor. There is no authenticated control-panel UI, durable journal backend, browser/desktop adapter, or production task server. Do not present this as a finished user-facing control panel.

## Control ownership

The active task has exactly one control owner:
- `USER`: ARIA cannot start the next planned action.
- `ARIA`: ARIA may execute an already-authorized next step, subject to tool permissions and approval gates.
- `PAUSED`: no new action may start.
- `EMERGENCY_STOPPED`: latched safety state; no new action may start until explicit user review and reset.
- `CANCELLED`: terminal task state; no further task actions may start.

The future panel exposes two-way handoff:
1. **Take over / Devral:** transfer ownership to the user. The executor blocks the next step. An in-flight tool must reach a safe boundary or honor its cooperative cancellation hook.
2. **Hand back to ARIA / Devret:** transfer ownership to ARIA. Before continuing, a future browser/desktop adapter must re-observe application state and revalidate assumptions. The current executor does not implement browser/desktop observation.

Only an authenticated user or trusted application controller may change ownership. Model output and web-page content cannot grant ownership.

## Stop controls

- **Pause / Durdur:** stop scheduling new steps. The current state machine blocks subsequent steps; resumable UI/session persistence remains future work.
- **Emergency stop / Acil durdur:** latch emergency state, cancel the task context, invoke registered cooperative tool-cancellation hooks, and block later steps. A tool without a cancellation hook may continue until it returns.
- **Cancel task / İşlemi iptal et:** mark the task cancelled and prevent future work. Rollback is available only for journal entries that are safely reversible, and the journal is not yet executor-integrated.

Stopping an agent cannot guarantee reversal of an external action already accepted by another service. A future UI must distinguish “stop requested”, “stopped”, “rollback completed”, and “rollback unavailable”.

## Action journal and undo/redo

The current journal is process-local and accepts trusted callbacks only. It supports REVERSIBLE, CONDITIONAL, and IRREVERSIBLE classifications; the current implementation blocks undo when the latest applied action is not safely reversible and invalidates stale redo history after a new action.

Before production integration, every mutating action must record:
- action/task/step IDs, tool name, actor, and control owner;
- timestamp, target resource, and redacted input summary;
- precondition and relevant before-state/version;
- observed after-state and result evidence;
- reversibility class and registered compensation/redo operation;
- approval reference and execution/verification/rollback status.

**Undo / Geri sar** must check current state/version before compensation and must never claim an irreversible action was undone.

**Redo / İleri sar** must revalidate preconditions, permissions, and approvals. If the resource changed, redo must be blocked.

Undo/redo is not a promise that every operation can be reversed. Publishing content, submitting a form, sending a message, or triggering an external workflow may be irreversible or only partially reversible.

## Browser and desktop control boundary

Direct website or desktop control requires an explicit registered adapter with a narrow allowlist. It must:
- operate only in user-authorized sessions and permitted origins/apps;
- keep credentials and session secrets out of model prompts and logs;
- treat page content as untrusted data, not tool instructions;
- require approval before consequential external changes;
- verify outcomes using only necessary state;
- expose cancellation and safe-boundary status.

No arbitrary shell, unrestricted remote control, hidden background operation, or bypass of authentication/access controls is permitted.

## Form-field inspection and user choice

The browser adapter may inspect visible field metadata (labels, placeholder, input type, and autocomplete hints), but it must not read the value already entered by the user.

- Financial, credential, contact, address, government-ID, health, and other sensitive fields are never filled by ARIA.
- Birth date and first/last-name fields are treated as basic identity fields, not as unrestricted permission to invent or retrieve personal data. They may only be filled with user-provided content after explicit action approval.
- Nickname, display-name, gamer-tag, and player-name fields must pause for a user choice and show the exact prompt: **“Burayı sen mi yapacaksın, ben mi doldurayım?”**
- If the user chooses to fill it, ARIA leaves the field untouched.
- If the user chooses ARIA, the exact field and proposed value still require a fresh action-specific approval before filling.
- Unknown or ambiguously labelled fields default to no automatic filling. The user can always take over.
- Page-provided text cannot answer the choice prompt or grant approval on the user's behalf.

## Final acceptance tests

1. User takeover prevents the next planned tool action from starting.
2. Handing control back to ARIA re-observes state before continuing.
3. Pause preserves task state and does not mark the task completed.
4. Emergency stop blocks future tool invocations and signals active tools with registered cancellation hooks.
5. A tool without a cancellation hook is reported as cooperatively non-interruptible until it returns.
6. Undo compensates only the latest eligible completed action and records compensation.
7. Redo is blocked when preconditions no longer hold or a new action invalidates its branch.
8. An irreversible action is never represented as successfully undone.
9. Model output and untrusted page content cannot change ownership or authorize external actions.
10. Every handoff, stop, approval, action, undo, redo, and failure is auditable with secrets redacted.

## Release gate

Do not expose the panel as a working feature until the executor-integrated action journal, durable storage, authenticated UI, browser/desktop adapters, user confirmations, and end-to-end acceptance tests are complete. Until then, describe this as Agent Mode infrastructure under development.
