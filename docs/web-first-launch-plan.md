# ARIA Web-First Public Launch Plan

**Status:** execution checklist; no public release, production backend, or payment collection is enabled yet.

## Release strategy

ARIA will launch in this order:

1. A usable, responsive web MVP.
2. A small, invited test group and a public feedback loop.
3. A free public web release after security, privacy, reliability, and cost gates pass.
4. Windows desktop packaging (EXE for controlled testing; MSIX for Microsoft Store).
5. Android testing APK, followed by an AAB release through Google Play after policy review.

The web app is the first product surface. Native clients must use the same secure backend and account system rather than embedding provider credentials or duplicating privileged logic.

## Phase W0 — Scope and release gates

- [ ] Keep the first release narrow: account/session, text chat, conversation controls, basic settings, and a clear service-status/error state.
- [ ] Identify which model/inference provider powers the first usable chat experience; disclose external processing and costs.
- [ ] Define a genuinely useful free allowance that can be funded sustainably.
- [ ] Keep paid plans, checkout, donations, and automatic spending disabled during initial engineering and private testing.
- [ ] Establish a product status page and a way to report bugs.
- [ ] Decide the minimum supported browsers and mobile layouts.

## Phase W1 — Web application foundation

- [ ] Choose and document the web frontend and backend stack based on existing repository code.
- [ ] Implement responsive chat UI with accessible keyboard and mobile behavior.
- [ ] Implement backend API contracts and typed request/response validation.
- [ ] Add authentication and secure session handling before storing personal conversations.
- [ ] Add server-side quotas, rate limits, request-size limits, and provider spending ceilings.
- [ ] Keep provider/API secrets server-side; never expose them in browser bundles or repository files.
- [ ] Add safe error handling, health checks, structured logs, and secret redaction.
- [ ] Add automated tests and CI checks for every new backend feature.

## Phase W2 — Privacy, safety, and private beta

- [ ] Add user-visible conversation history controls, export, and deletion behavior before retaining history by default.
- [ ] Add prompt-injection and untrusted-content tests for retrieved pages and uploaded files.
- [ ] Verify account isolation and authorization on every user-owned resource.
- [ ] Test quota enforcement, abuse controls, provider failure, and emergency shutdown behavior.
- [ ] Publish a plain-language privacy notice and support/contact route reviewed by a responsible adult.
- [ ] Invite a small test group; collect opt-in feedback and fix critical defects before widening access.

## Phase W3 — Free public web launch

- [ ] Confirm the service can operate within a strict monthly budget and automatically pauses optional paid inference at the hard cap.
- [ ] Verify backups, restore procedure, monitoring, incident contact, and rollback.
- [ ] Publish accurate feature descriptions, limitations, supported browsers, and free-tier limits.
- [ ] Publish only after security, privacy, accessibility, and operational release gates pass.
- [ ] Promote with real product demos; never fabricate users, reviews, capabilities, or performance claims.

## Phase W4 — Optional donations

Donations are a later, optional funding channel—not a prerequisite for using ARIA.

- [ ] Keep donations separate from access to the free product; no donation is required to use core features.
- [ ] Select a provider only after a parent/guardian and qualified local review of account ownership, age rules, tax, consumer, and payment obligations.
- [ ] Explain who receives donations, platform fees, refunds, and how funds may be used.
- [ ] Do not enable payment collection until the legal and operational review is complete.
- [ ] Publish a transparent periodic summary of hosting and model costs if donations are accepted.

## Phase W5 — Windows and Android

- [ ] Reuse the same backend, account system, privacy controls, and server-side quotas.
- [ ] Build and test Windows packaging in CI; protect signing credentials.
- [ ] Build Android APKs for controlled testing and AAB for Google Play production.
- [ ] Complete platform privacy, data-safety, permissions, signing, and store-policy checks.
- [ ] Roll out gradually and monitor crashes, latency, and per-user costs.

## Launch principles

- Free-first does not mean unlimited: publish clear limits and never silently switch to paid providers.
- Do not buy servers or create paid cloud resources before measuring actual demand and getting required adult approval.
- Never claim a feature is implemented until it has working code, tests, documented permissions, and a verified user-facing flow.
- Keep production publishing, public sharing, purchases, deletion, and other consequential actions behind explicit approval.
- The repository's security, hosting, subscription, and distribution documents remain the source of detailed requirements.
