# ARIA GitHub Agent — Read-only adapter

**Status:** prototype adapter with mocked tests; no live GitHub credentials are configured by this module.

## Available operations

- Read repository metadata.
- List repository root or nested contents.
- Read a single file's GitHub Contents API metadata/content response.
- Read GitHub Actions workflow runs.

Every request passes through `GitHubAccessPolicy.authorize_read`; repositories outside the configured allowlist are rejected before network access. File paths are validated before they are sent. Credentials are read from a server-side constructor argument or `ARIA_GITHUB_TOKEN` environment variable and are never included in error messages.

## Deliberate limits

This module has no write methods. It cannot create branches, commit files, open pull requests, merge, deploy, or change repository settings. The separate approval primitives are not wired to a write API. Do not expose tokens to a browser, desktop/mobile package, model prompt, or repository file.

The adapter uses mocked transport in tests. A live GitHub App installation, secure token storage/rotation, authenticated ARIA backend, audit logging, and production security review remain outstanding.

## Test

Run `python -m pytest -q`.
