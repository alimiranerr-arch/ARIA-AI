# ARIA GitHub Security Policy — Foundation

**Status:** local policy primitives and unit tests only; not a live GitHub integration.

## What this adds

- An explicit repository allowlist for reads and writes.
- A verified default-branch requirement; writes to that branch are denied.
- One-use approval tokens bound to a single repository, operation, branch, and (for commits) exact paths and SHA-256 patch digest.
- Rejection of traversal paths, .git paths, credential/private-key files, environment files, and GitHub Actions workflow files.
- Display-safe provider error messages that do not include response bodies.

## Critical integration boundary

The issue_approval method is a trusted-backend method. The future ARIA API must call it only after authenticating the user and receiving an explicit confirmation in a trusted UI. It must never be exposed directly as a model-callable tool or callable using a model-supplied approved=True flag.

The application must call consume_approval immediately before the corresponding write, then perform only that exact operation. Approval tokens are in-memory in this prototype; production requires a secure, short-lived, user-bound approval store with replay protection and audit events.

## Not implemented

This policy module does not authenticate users, discover GitHub installations, call GitHub, create branches/commits/pull requests, store credentials, or enforce repository permissions at GitHub. It is not a production authorization service. The existing GitHub connector on the development branch must be integrated through this policy before any write endpoint is exposed.

## Tests

Run:

    python -m pytest -q
