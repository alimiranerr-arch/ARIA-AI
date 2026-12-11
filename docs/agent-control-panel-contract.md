# Agent Control Panel: Handoff, Stop, Undo, and Redo

## Status and scope

This document is a product and engineering contract for the future ARIA Agent Mode control panel. It is a specification, not an implemented UI or runtime capability. The current runner executes a validated plan sequentially; it does not yet provide live UI control handoff, browser/desktop control, undo/redo, or a durable action journal.

## Control ownership

The active task has exactly one control owner:
- `USER`: the agent must not start or continue task actions. It may observe only when the user has explicitly allowed observation.
- `ARIA`: the agent may execute the already-authorized next step, subject to the task's tool permissions and approval gates.
- `PAUSED`: no new action may start; in-flight actions are asked to stop at their safest supported boundary.
- `EMERGENCY_STOPPED`: a latched safety state. No new action may start until the user explicitly reviews and resets the task.

The panel exposes two-way handoff:
1. **Take over / Devral:** transfer ownership to the user. ARIA stops scheduling new actions and waits for any in-flight action to reach a safe boundary.
2. **Hand back to ARIA / Devret:** transfer ownership to ARIA. ARIA first re-reads the current application state, checks whether the task assumptions still hold, and presents or resumes the next valid step. It must not blindly replay stale coordinates, page elements, or assumptions.

A handoff is an explicit state transition recorded in the task event log with actor, timestamp, previous owner, new owner, and reason. Only the authenticated user or trusted application controller may change ownership; model output and web-page content cannot grant ownership.

## Stop controls

- **Pause / Durdur:** stop scheduling new steps. Preserve task state and allow the user to resume.
- **Emergency stop / Acil durdur:** latch the emergency state, cancel queued work, signal cancellation to active tools, close or release controllable sessions where safe, and block all new tool calls. Emergency stop must not depend on the model responding.
- **Cancel task / İşlemi iptal et:** mark the task cancelled, stop future work, then offer a compensating rollback for journal entries that are safely reversible.

Stopping an agent cannot guarantee reversal of an external action already accepted by another service. The UI must distinguish “stop requested”, “stopped”, “rollback completed”, and “rollback unavailable”.

## Action journal and undo/redo

Every mutating action must produce a journal entry before execution and finalize it after observing the result. An entry should include:
- unique action and task IDs, step ID, tool name, actor and control owner;
- timestamp, target application/resource, and redacted input summary;
- precondition and relevant before-state snapshot or version identifier;
- observed after-state and result evidence;
- reversibility classification and the registered compensation/redo operation;
- approval reference for external side effects;
- execution, verification, and rollback status.

Reversibility classes:
- **REVERSIBLE:** a tested compensation operation exists and can restore the relevant prior state.
- **CONDITIONALLY_REVERSIBLE:** compensation is possible only if the resource has not changed or the external service still permits it; re-check preconditions and ask the user where needed.
- **IRREVERSIBLE:** no reliable compensation exists. Never label it as undoable.

**Undo / Geri sar** selects the latest successfully completed, reversible action in the current task's journal. It checks current state/version before compensation, asks for confirmation if the rollback is consequential or could overwrite newer user work, then records the compensation as a new journal event. It never deletes history.

**Redo / İleri sar** reapplies the exact undone action only after revalidating its preconditions, permissions, and any required approval. If the resource has changed, redo is blocked and the user is told why.

Undo/redo is not a promise that every operation can be reversed. Sending a message, publishing content, submitting a form, making a payment, or triggering a third-party workflow may be irreversible or only partially reversible. In those cases ARIA must explain the limitation and offer safe next steps rather than claim success.

## Browser and desktop control boundary

Direct website or desktop control must use an explicit, registered adapter with a narrow allowlist. The adapter must:
- operate only in user-authorized sessions and permitted origins/apps;
- keep credentials and session secrets out of model prompts and logs;
- treat page content as untrusted data, not tool instructions;
- show the target and intended action before consequential external changes;
- capture enough state to verify outcomes without collecting unrelated private content;
- expose cancellation and safe-boundary status to the controller.

No arbitrary shell, unrestricted remote control, hidden background operation, or bypass of authentication/access controls is permitted.

## Minimum acceptance tests

1. User takeover prevents the next planned tool action from starting.
2. Handing control back to ARIA re-observes state before continuing.
3. Pause preserves the task and does not mark it completed.
4. Emergency stop blocks all subsequent tool invocations, even if the planner continues returning steps.
5. Undo compensates only the latest eligible completed action and records the compensation.
6. Redo is blocked when its preconditions no longer hold.
7. An irreversible action is never represented as successfully undone.
8. A cancellation during an in-flight operation reports whether the external side effect may already have occurred.
9. Model output and untrusted page content cannot change control ownership or authorize external actions.
10. Every handoff, stop, approval, action, undo, redo, and failure is auditable with secrets redacted.

## Release gate

Do not expose the panel as a working feature until the state machine, action journal, adapter cancellation contract, user-facing confirmations, and acceptance tests are implemented and pass on supported platforms. Until then, describe this as planned Agent Mode functionality.
