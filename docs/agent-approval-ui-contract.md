# Agent Mode approval UI contract

## Status

This is an implementation contract for a future application layer. The repository currently contains the Python agent core and approval primitive, but no web server, frontend, authenticated session layer, or production shared approval store. These endpoints are proposed interfaces, not working routes.

## Trust boundaries

- The planner/model may propose an action but cannot approve it, issue a token, choose the authenticated user ID, or call an approval endpoint.
- The server derives the user identity from its authenticated session.
- The browser displays a server-produced, immutable summary of the exact action. It must not reconstruct or edit the arguments being approved.
- Only the server may call `AgentApprovalManager.issue_approval`, after verifying an authenticated user's explicit confirmation.
- The executor consumes the resulting token server-side. Never send it to the model, include it in prompts, or write it to ordinary logs.

## Proposed interaction

1. The agent produces a validated plan. Read-only and workspace steps follow their own permission rules.
2. Before an external step, the server creates a pending approval record containing task ID, step ID, tool name, canonical argument digest, a human-readable action summary, and expiry.
3. The UI displays the exact destination, operation, content or data to be sent, and material consequences. Sensitive values are redacted without changing the underlying action digest.
4. The user explicitly confirms or rejects that specific step. No pre-checked confirmation and no blanket approval for future steps.
5. On confirmation, the server re-checks session identity, CSRF protection, pending record expiry, and that the plan/step/payload are unchanged. It then issues the one-use approval token.
6. The server passes the token directly to the executor. The executor consumes it once. A changed action requires a new confirmation.
7. The audit record stores the decision, user/session reference, task/step/tool identifiers, payload digest, timestamps, and outcome—but never the raw token or secrets.

## Suggested API shape (not implemented)

- `POST /agent/tasks/{task_id}/approvals`: authenticated server-side creation of a pending approval challenge for one validated external step. The client cannot choose a user ID, tool permission, or arbitrary argument payload.
- `GET /agent/tasks/{task_id}/approvals/{approval_id}`: returns only the display-safe action summary and expiry to the same authorized user.
- `POST /agent/tasks/{task_id}/approvals/{approval_id}/decision`: accepts an explicit `approve` or `reject` decision, protected by same-origin CSRF defenses and session authorization. The server revalidates the exact pending action before issuing/consuming approval.
- The raw one-use token remains server-side and is never returned in an API response.

These route names are illustrative. Do not expose them until backed by a real authenticated application and shared atomic store.

## Required security properties

- Deny by default; no approval means no external side effect.
- Bind every decision to one user, task, step, tool, exact canonical arguments, and short expiry.
- Atomic one-time consumption across all application workers. An in-memory manager is insufficient for a multi-worker deployment.
- Protect against CSRF, session fixation, replay, duplicate submissions, concurrent approval races, and task/plan replacement.
- Re-check authorization immediately before execution; a confirmation is not a permanent grant.
- Use idempotency keys for the decision request, while ensuring retries cannot execute the external action twice.
- Show the destination and consequential details before the user confirms. Provide a clear reject/cancel path.
- Log decisions and outcomes with redaction. Never log credentials, raw tokens, or full sensitive payloads.
- Apply per-user and per-task rate limits, pending-challenge limits, and short retention.
- For minors, do not enable payments, public publishing, account changes, or other legally consequential integrations without the required guardian/platform authorization.

## Acceptance tests before release

- Unauthenticated, wrong-user, expired, rejected, modified-payload, modified-tool, modified-step, and modified-task attempts are denied.
- Two workers racing to consume one approval result in exactly one winner.
- A restart does not resurrect or silently approve an old challenge.
- Duplicate decision requests do not duplicate the external action.
- Model output containing approval IDs, tokens, or claims of user consent has no authority.
- UI shows the precise action and consequences; reject and cancel paths work.
- Audit logs contain no raw token or secret.
- External tools independently validate destinations, payloads, and least-privilege scopes.
- End-to-end tests prove that no external handler runs before explicit confirmation.

## Release gate

Do not describe approval UI or production approvals as implemented until an actual authenticated app, shared atomic store, CSRF/session protections, audit trail, and end-to-end tests exist. The current `AgentApprovalManager` is a tested in-process primitive only.
