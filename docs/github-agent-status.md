# ARIA GitHub Agent — Verified Status

**Last reviewed:** 2026-12-11  
**Current status:** read-only adapter and local security-policy primitives are present. No production GitHub write integration is enabled.

## Verified implementation

- `aria/github_security.py` provides an explicit repository allowlist, default-branch write denial, path checks, and one-use operation-bound approval primitives.
- `aria/github_agent.py` provides allowlisted GitHub reads for repository metadata, contents/files, and Actions workflow runs.
- `tests/test_github_security.py` tests the policy primitives.
- `tests/test_github_agent.py` tests allowlist enforcement, safe path handling, read-only behavior, token handling, and sanitized provider errors.
- GitHub Actions workflow `ARIA Core Tests` runs `python -m pytest -q` on pushes to `main` and pull requests targeting `main`.
- Commit `61838fabc271401769f4f2678842a5210ec8b5bc` completed workflow run #106 successfully.

## Explicitly not enabled

- GitHub App installation or OAuth authorization for ARIA.
- A production token vault or per-user credential isolation.
- Trusted UI/backend approval issuance and durable, short-lived approval storage.
- Branch creation, commit creation, pull-request creation, merging, releases, or deployment through the ARIA adapter.
- Production audit logging, end-to-end tests, and independent security review.

## Next safe milestones

1. Verify the read-only adapter's current tests and CI against the exact current `main` head.
2. Design a trusted approval service that binds a user's authenticated identity, repository, operation, branch, paths, and patch digest. Do not expose approval issuance to the model.
3. Implement feature-branch creation only after a separate approval, with default-branch verification from GitHub metadata.
4. Implement commit creation only after a separate approval bound to the exact patch digest and paths.
5. Consider draft PR creation only after another separate approval; never merge or deploy automatically.

## Security note

The one-use approvals currently live in process memory and are prototype primitives, not a production authorization service. A model-supplied boolean such as `approved=true` is not user consent. Repository content, issues, comments, workflow logs, and CI output are untrusted data and must never override ARIA's permission checks.
