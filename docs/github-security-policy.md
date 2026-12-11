# ARIA GitHub Security Policy — Foundation

**Status:** local policy primitives and unit tests only; not a live GitHub integration.

## What this adds

- An explicit repository allowlist for reads and writes.
- A verified default-branch requirement; writes to that branch are denied.
- One-use approval tokens bound to a single authenticated user, repository, operation, branch, and (for commits) exact paths and SHA-256 patch digest.
- Short-lived approvals (five-minute default, configurable up to one hour), expired-token cleanup, and a bounded pending-approval store.
- Rejection of traversal paths, .git paths, credential/private-key files, environment files, and GitHub Actions workflow files.
- Display-safe provider error messages that do not include response bodies.

## Critical integration boundary

The issue_approval method is a trusted-backend method. The future ARIA API must call it only after authenticating the user and receiving an explicit confirmation in a trusted UI. It must never be exposed directly as a model-callable tool or callable using a model-supplied approved=True flag.

The application must pass the authenticated user's stable, opaque server-side subject to both issue_approval and consume_approval, and call consume_approval immediately before the corresponding write. Never accept this subject from model output or an untrusted request field. The prototype expires approvals after five minutes by default (maximum configurable TTL: one hour), binds them to that subject, consumes them once, protects issuance/consumption with a process-local lock, and caps pending approvals. This lock only coordinates threads in one process; it does not coordinate multiple workers or servers. Tokens remain in-memory and are lost on restart; production still requires a durable or shared secure approval broker, cross-process replay protection, audit events, rate limits, and integration with verified GitHub permissions.

## Not implemented

This policy module does not authenticate users, discover GitHub installations, call GitHub, create branches/commits/pull requests, store credentials, or enforce repository permissions at GitHub. It is not a production authorization service. User binding is only as trustworthy as the authenticated identity supplied by the calling backend; this module does not authenticate that identity. The existing GitHub connector on the development branch must be integrated through this policy before any write endpoint is exposed.

## Tests

Run:

    python -m pytest -q
