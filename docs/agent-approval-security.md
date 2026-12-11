# Agent Mode approval tokens

The approval manager is an in-memory backend primitive, not a finished consent UI.

## What an approval is bound to

A one-use token is bound to all of the following:

- task ID;
- plan step ID;
- exact tool name;
- SHA-256 digest of canonicalized JSON arguments;
- authenticated user ID from trusted server-side authentication.

Tokens expire after a short configurable lifetime (five minutes by default), are consumed once, and are discarded on mismatch or expiry. Pending approvals are capacity-limited. Argument data is restricted to bounded JSON-compatible values before hashing.

## Required integration boundary

- Only trusted application/backend code may call `issue_approval`, and only after showing the user the exact action and receiving confirmation.
- Never expose approval issuance, the approval vault, authenticated user IDs, or raw approval tokens to the planner/model as tools or prompt content.
- Obtain the user ID from the authenticated server session; never accept it from model output or a client-supplied arbitrary field.
- Show the exact destination, content, and consequences of an external action immediately before confirmation.
- Do not reuse a token after changing the plan, step, tool, arguments, task, or user.
- Keep tokens secret and out of logs, telemetry, URLs, and persisted model context.

## Current limitations

The manager stores tokens in process memory. Restarting the process invalidates them, and multiple application workers do not share approvals. A production deployment needs a shared, atomic, short-lived server-side store (or equivalent transactional mechanism), authenticated UI integration, CSRF/session protections, and audit logging. The repository does not yet implement that UI or production storage. This primitive alone does not make an external tool safe; each tool still needs its own validation and least-privilege policy.
