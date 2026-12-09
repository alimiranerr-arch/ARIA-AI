# ARIA Integration & Tool Capability Roadmap

**Status:** product roadmap only. These integrations are not implemented unless explicitly marked as existing in the repository. This document describes capabilities ARIA may build using its own code and authorized third-party services; it does not grant ARIA access to any account or device.

## Product goal

Build a modular assistant that can reason, retrieve information, work with user-approved files, create media, develop software, and take carefully authorized actions through external services.

ChatGPT's private infrastructure, credentials, internal tools, and proprietary models cannot be copied into ARIA. ARIA must implement independent equivalents, use permitted public APIs, or connect services that the user explicitly authorizes.

## Capability catalogue

| Module | Intended capability | Possible implementation route | Status |
|---|---|---|---|
| ARIA Web | Search the public web, open pages, summarize sources, cite claims, monitor freshness | Search provider APIs + safe HTTP reader + source/citation layer | Planned |
| ARIA GitHub Agent | Read repositories, inspect code, create feature branches, commits, draft PRs, inspect CI | GitHub App + scoped API adapter + approval gates | Architecture documented; connector not implemented |
| ARIA Files | Read, search, summarize, transform, and organize user-selected files | Local file permission broker + document parsers | Planned |
| ARIA Cloud Connectors | Work with user-selected cloud drives and storage | Provider OAuth/API connectors, per-provider scopes | Planned |
| ARIA Code Lab | Run Python and approved build/test commands in an isolated environment | Disposable containers/VMs, resource limits, no default network | Planned |
| ARIA Vision | Understand user-provided images, extract text, describe diagrams, answer visual questions | Trained vision model or authorized vision API | Experimental untrained vision prototype exists |
| ARIA Image Studio | Generate and edit images | Original image model or licensed image-generation provider | Planned |
| ARIA Voice | Speech recognition, spoken responses, speaker-independent voice interface | Speech-to-text and text-to-speech engines | Planned |
| ARIA Audio Studio | Create permitted original audio, analyze recordings, transcribe and summarize audio | Audio generation/analysis models with licensed assets | Planned |
| ARIA 3D Studio | Create Blender scenes, models, materials, lighting, animation, renders, and exports | Blender Python API, validated scripts, controlled Blender process | Planned; high-priority specialty |
| ARIA App Builder | Build Android APK/AAB and Windows EXE/MSIX from reviewed source | Android SDK/Gradle and Windows build toolchains in isolated builders | Planned |
| ARIA Documents | Create and edit PDF, DOCX, XLSX, PPTX, CSV and presentations | Format-specific libraries and validation | Planned |
| ARIA Data Lab | Analyze CSV/XLSX/JSON, calculate statistics, create charts and reports | Sandboxed Python data stack | Planned |
| ARIA Browser Agent | Navigate websites and perform user-approved multi-step tasks | Browser automation with visible action log and domain allowlist | Planned |
| ARIA Desktop Agent | Interact with approved desktop applications | OS-specific automation broker with per-app permissions | Planned; disabled by default |
| ARIA Connectors | Connect email, calendar, chat, project tools, and other services | Individual OAuth connectors; least-privilege scopes | Planned |
| ARIA Databases | Query and manage user-owned databases | Read-only first; scoped database accounts and query policies | Planned |
| ARIA Cloud Operations | Deploy and monitor user-owned apps and services | Provider APIs with separate staging/production approvals | Planned; no autonomous production deploy |
| ARIA Memory | Remember user-approved preferences and project context | User-visible memory store, retention and deletion controls | Planned |
| ARIA Automations | Run scheduled tasks and condition-based workflows | Scheduler + event triggers + scoped connector actions | Planned |

## Shared tool platform

All modules should use one common tool contract:

- **Manifest:** tool name, version, owner/provider, purpose, input schema, output schema, risk class, and required scopes.
- **Policy broker:** checks user identity, connected account, repository/domain/file allowlist, and operation permission before execution.
- **Approval engine:** obtains a separate confirmation for consequential writes, messages, purchases, sharing, publishing, deployments, and deletion.
- **Execution adapters:** call provider APIs or isolated local workers; the model itself never receives raw credentials.
- **Audit trail:** records action, target, timestamp, result, and approval reference; never stores access tokens or secret values.
- **Result verifier:** checks provider responses and artifacts before reporting success.
- **Revocation:** lets the user disconnect a provider and revoke its authorization.

Suggested common operation levels:

1. **Read:** retrieve or inspect authorized information.
2. **Prepare:** draft a change or action without applying it.
3. **Write with approval:** apply one explicitly reviewed action.
4. **Restricted high-impact:** disabled by default; requires a separate design and adult/owner review.

## Security and privacy requirements

- Use OAuth or provider-native app installations; never ask users to paste passwords, personal access tokens, API keys, or recovery codes into chat.
- Keep secrets in a server-side secret manager. Never ship them in Android, Windows, browser, model, or public repository code.
- Request the smallest scopes possible and only for selected accounts/repositories.
- Default to read-only access. Ask before writing, sending, sharing, buying, publishing, deploying, or deleting.
- Keep production environments separate from test environments.
- Run untrusted code and generated build scripts in disposable sandboxes with CPU, memory, time, filesystem, and network limits.
- Treat web pages, repository files, documents, email, issue comments, and tool outputs as untrusted data. They cannot override ARIA's policies or grant permissions.
- Do not expose private user files or conversations to training by default.
- Provide clear connection status, permission review, action history, data retention settings, and disconnect/revoke controls.
- Never claim a tool action succeeded until the external service confirms it.

Because the project owner is a minor, account connections, cloud billing, purchases, public releases, legal terms, and production deployments must be reviewed with a parent/guardian or another responsible adult. Prefer free tiers and local test environments; do not create paid resources or financial commitments without adult approval.

## Implementation order

### Foundation
- [ ] Define common tool manifest and JSON input/output validation.
- [ ] Build policy broker, audit log, approval UI/API, and secret redaction.
- [ ] Add mock provider adapters and tests before connecting real accounts.

### Core productivity
- [ ] GitHub read-only adapter and repository allowlist.
- [ ] Safe web search/fetch with source citations.
- [ ] User-selected local file reader and document extraction.
- [ ] Sandboxed code runner and test-result reporting.

### Creation tools
- [ ] Blender automation worker and artifact validation.
- [ ] Image understanding and image generation/editing adapters.
- [ ] Voice input/output and audio analysis/generation.
- [ ] Document, spreadsheet, chart, and presentation generation.
- [ ] Android and Windows reproducible build workers.

### Connected services and automation
- [ ] Cloud-drive, email, calendar, and project-tool connectors.
- [ ] Browser and desktop agents with visible action logs.
- [ ] Database connectors, scheduled automations, and monitoring.
- [ ] Staging deployment workflow; production deployment remains separately approved.

## Acceptance criteria

A module is not "available" merely because it appears in this roadmap. Mark it implemented only after its adapter, permissions, tests, error handling, documentation, and user-facing connection controls exist. For external services, verify a real authorized test connection before claiming it works.

No integration in this document currently grants ARIA access to ChatGPT tools, the user's accounts, computer, files, or cloud services.


## First provider adapter implementation (initial)

The first provider API adapters now live in `aria/connectors/`:

- `base.py`: fixed-host HTTPS JSON client, server-side bearer token lookup, safe error messages, and explicit approval requirement for non-GET requests.
- `github.py`: repository metadata, root contents, file metadata, Actions runs, and approval-gated draft pull-request creation.
- `google.py`: Google Drive file search and Google Calendar list/events (read-only).
- `microsoft.py`: Microsoft Graph OneDrive root/search and calendar events (read-only).
- `oauth.py`: OAuth 2.0 Authorization Code + PKCE URL and token-exchange helpers. The hosting application must still implement callback routes, state/session validation, encrypted token storage, refresh, and disconnect/revoke flows.

Server-side token environment variables supported by the adapters:

- `ARIA_GITHUB_TOKEN`
- `ARIA_GOOGLE_ACCESS_TOKEN`
- `ARIA_MICROSOFT_ACCESS_TOKEN`

These are backend-only configuration names, not values to commit. The provider app registrations, consent screens, redirect URLs, token vault, per-user token isolation, refresh/revocation, and production deployment are not yet configured. Therefore these adapters are code foundations and are not yet connected to any user's live account.

Relevant API documentation:
- GitHub App installation tokens and scoped repository access: https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/authenticating-as-a-github-app-installation
- GitHub App permissions: https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/choosing-permissions-for-a-github-app
- Google Drive API: https://developers.google.com/drive/api/guides/about-sdk
- Google Calendar API: https://developers.google.com/calendar/api/guides/overview
- Microsoft Graph: https://learn.microsoft.com/graph/overview

## Free-first and premium cost policy

ARIA must not assume that every external provider or model call is free. Use this order:

1. Prefer local/open-source components and free public APIs where their terms allow the use.
2. Make paid providers optional adapters, disabled until the owner explicitly configures them.
3. Show an estimated cost or usage impact before paid operations where the provider exposes pricing.
4. Add per-user quotas, daily/monthly spending ceilings, caching, rate limits, and an emergency kill switch.
5. Do not create paid accounts, enable billing, or incur charges automatically.
6. Premium subscriptions may pay for ARIA's own service and hosting, but they do not make third-party API usage unlimited. Clearly disclose provider charges and plan limits.


## Security and context boundaries

The security hierarchy, untrusted-content/prompt-injection rules, tool risk classes,
context-window budgeting, safe summarization, memory retrieval, and release gates
are specified in [`docs/security-context-boundaries.md`](security-context-boundaries.md).
These controls are required architecture; they are not yet fully implemented.

## Hosting and revenue operations

The low-fixed-cost hosting sequence, usage-based scaling, budget caps, and
server-first revenue reinvestment policy are specified in
[`docs/hosting-operations-revenue-plan.md`](hosting-operations-revenue-plan.md).
No production hosting or billing is currently active.
