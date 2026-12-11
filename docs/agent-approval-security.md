# Agent Mode approval tokens

The approval manager uses an atomic `ApprovalStore` interface. It supports a
thread-safe in-memory reference store and a durable SQLite single-host store.

## What an approval is bound to

A one-use token is bound to all of the following:

- task ID;
- plan step ID;
- exact tool name;
- SHA-256 digest of canonicalized JSON arguments;
- authenticated user ID from trusted server-side authentication.

Tokens expire after a short configurable lifetime (five minutes by default),
are consumed once, and are discarded on mismatch or expiry. Pending approvals
are capacity-limited. Argument data is restricted to bounded JSON-compatible
values before hashing.

## Storage options

- `InMemoryApprovalStore` is for tests and single-process development. It is
  lost on restart and is not shared across workers.
- `SQLiteApprovalStore` persists records across restarts and coordinates
  concurrent processes on one host through SQLite transactions. It stores a
  hash of the opaque token rather than the token itself. Use only a local
  filesystem with SQLite locking semantics; this is not a distributed store.

See [the approval storage contract](agent-approval-store-contract.md).

## Required integration boundary

- Only trusted application/backend code may call `issue_approval`, and only
  after showing the user the exact action and receiving confirmation.
- Never expose approval issuance, the approval vault, authenticated user IDs,
  or raw approval tokens to the planner/model as tools or prompt content.
- Obtain the user ID from the authenticated server session; never accept it
  from model output or a client-supplied arbitrary field.
- Show the exact destination, content, and consequences of an external action
  immediately before confirmation.
- Do not reuse a token after changing the plan, step, tool, arguments, task,
  or user.

## Current limitations

The repository still has no authenticated application server or consent UI,
so neither storage backend makes external actions production-ready. No
Redis/multi-host store, CSRF/session controls, or audit service is implemented.
Each external tool still needs its own validation and least-privilege policy.
