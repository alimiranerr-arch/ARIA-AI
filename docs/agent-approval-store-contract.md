# Agent Mode approval store contract

This document defines the adapter contract for storing one-use external-action
approvals safely across application workers.

## Interface

Implement `aria.agent_approval_store.ApprovalStore`:

- `issue(token, approval, expires_at, now=..., max_pending=...)` returns
  true only when the record was inserted. Expired entries must be pruned,
  capacity checked, and insertion performed as one atomic operation.
- `consume(token)` atomically deletes and returns the record as
  `(approval, expires_at)`, or returns `None` when absent. Exactly one
  concurrent consumer may win.

All expiry values are Unix timestamps. Do not persist process-local monotonic
clock readings because they cannot be compared across process restarts.

## Security requirements for a production adapter

- Store only on the trusted server side; never expose raw tokens to the model,
  browser storage, URLs, logs, or analytics.
- Use cryptographically secure opaque tokens; do not derive tokens from task
  IDs, user IDs, or action contents.
- Enforce capacity and one-use consumption transactionally across workers.
- Apply TTL expiration in the store and reject expired records again at consume.
- Restrict read/write access to the application service identity.
- Do not log approval payloads or raw tokens; audit only safe metadata.
- Treat storage errors as fail-closed: do not execute the external action.

## Implemented versus pending

Implemented:
- a Python protocol for the atomic adapter contract;
- a thread-safe in-memory reference adapter;
- manager injection of a store implementation;
- Unix timestamp expiry semantics.

Not implemented:
- Redis, SQL, or cloud-backed adapter;
- durable storage across restarts;
- authenticated application server, consent UI, CSRF/session controls, or audit
  service.

The in-memory adapter is for development and tests only. This contract is not
evidence that a production persistent store exists.
