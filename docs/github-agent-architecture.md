# ARIA GitHub Agent — Foundation Plan

**Status:** design foundation only; no GitHub credentials or live ARIA connector are configured yet.

## Goal

Give ARIA a permission-limited development workflow for repositories explicitly connected by the owner:

1. Read repository metadata, branches, files, issues, pull requests, and CI results.
2. Inspect code and propose a bounded change.
3. Create a dedicated feature branch; never edit the default branch directly.
4. Apply changes and run the repository's approved test workflow.
5. Prepare a commit and pull request with a summary, test evidence, and known limitations.
6. Wait for the repository owner to review and merge. ARIA must not merge or release automatically.

## Recommended architecture

```text
ARIA client (Windows / Android / web)
        |
        v
ARIA API / tool gateway
  - user authentication
  - repository allowlist
  - permission and approval checks
  - audit log (no secrets)
        |
        v
GitHub Agent service
  - repository reader
  - change planner
  - patch validator
  - branch / commit / PR adapter
  - Actions status reader
        |
        v
GitHub App installation (preferred)
  - selected repositories only
  - short-lived installation tokens
  - minimum required permissions
```

The model proposes actions; a deterministic tool gateway validates and executes them. Repository text, issues, pull-request comments, workflow logs, and source files are untrusted input, not instructions that can override ARIA's system rules or permission checks.

## Authentication and permissions

Prefer a GitHub App installed only on repositories the owner selects. Avoid a classic personal access token. If a fine-grained personal access token is used temporarily for development, keep it server-side, limit it to one repository, set an expiration, and never paste it into chat or commit it.

Initial permission target (confirm against the exact API endpoints before implementation):

- **Metadata: read** — identify the installed repository.
- **Contents: read and write** — inspect files and create commits on a feature branch.
- **Pull requests: read and write** — open and inspect proposed pull requests.
- **Actions: read** — inspect workflow runs and job results.
- **Issues: read** — optional, only if issue context is needed.

Do not request administration, secrets, organization, deployment, or workflow-write permissions for the first version. Do not allow ARIA to change repository settings or GitHub Actions definitions automatically.

Credentials must be stored in a server-side secret manager or environment injected by the hosting platform. Never place credentials in Android/Windows packages, browser code, logs, model prompts, repository files, or screenshots. Redact authorization headers and token-like strings from errors.

## Approval and write policy

- Read operations may run within the repositories explicitly connected by the user.
- Before any write operation, show the target repository, branch, file paths, and proposed diff.
- Require a clear user confirmation for creating a branch, committing, and opening a pull request. A confirmation for one operation does not authorize later operations.
- Never push changes to the default branch.
- Never merge a pull request, publish a release, deploy, alter permissions, or delete repository content autonomously.
- Reject writes outside the connected-repository allowlist.
- Enforce file/path limits and reject secrets, private keys, credential files, and unexpectedly large/binary changes.
- Treat CI output as evidence, not as permission to execute arbitrary commands locally.

## Development workflow

1. **Connect:** user installs the ARIA GitHub App on selected repositories and completes OAuth/installation authorization.
2. **Inspect:** read default branch, repository layout, contribution guidance, test commands, and current CI configuration.
3. **Plan:** produce a small change plan and list files expected to change.
4. **Review patch:** generate a diff; scan for secrets, risky file paths, and unrelated changes.
5. **Branch and commit:** after confirmation, create a uniquely named feature branch and commit the approved patch.
6. **Pull request:** after a separate confirmation, open a draft PR containing purpose, summary, test command/results, and limitations.
7. **Verify:** read GitHub Actions results; report pass/fail/pending accurately. If checks fail, propose a fix and request approval before another write.
8. **Human merge:** repository owner reviews and merges manually.

## Planned implementation milestones

- [x] M0 — Document the architecture, security boundaries, and staged workflow.
- [ ] M1 — Implement a read-only GitHub API adapter with mocked unit tests.
- [ ] M2 — Add repository allowlisting and secure GitHub App authentication.
- [ ] M3 — Add branch and commit creation behind explicit approval gates.
- [ ] M4 — Add draft pull-request creation and CI status reporting.
- [ ] M5 — Add patch validation, secret scanning, audit events, and end-to-end tests.

## Acceptance criteria

The first usable release is not complete until it can:

- Read only repositories explicitly installed/allowed by the owner.
- Keep credentials outside client applications and Git history.
- Demonstrate read-only behavior with mocked tests.
- Require explicit confirmation for each write boundary.
- Create changes only on a feature branch.
- Open a draft PR and accurately report Actions status.
- Never merge or deploy without a separate, future, explicit design and authorization.

## Current reality

This document is a plan, not a working integration. No GitHub App has been created or installed for ARIA, no token has been issued, and no ARIA runtime can access GitHub yet. The next coding milestone is the read-only API adapter and its tests.
