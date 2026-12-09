# ARIA Distribution Targets

Status: product and release architecture proposal. No store submission or public release is currently complete.

ARIA is intended to ship through three user-facing distribution channels:

1. **Web application** — the primary cross-platform experience.
2. **Microsoft Store application** — a Windows desktop package.
3. **Google Play application** — an Android app distributed as an APK/AAB through Google Play.

## Shared product foundation

All three clients should use the same ARIA account system, server-side entitlement checks, usage metering, connector authorization, and user settings. Plan limits must be enforced by the backend; hiding premium controls in a client is not security.

Keep the core API and account service platform-neutral. Use a shared design system where practical, but allow each client to follow its platform's navigation, accessibility, and security conventions.

## Channel architecture

### Web

- Responsive web application for desktop, tablet, and mobile browsers.
- Secure sign-in, account settings, plan and usage dashboard.
- Web-based chat, file workflows, and authorized connector management.
- Progressive Web App support may be considered, but it does not replace native store packaging.

### Microsoft Store / Windows

- Windows desktop client, preferably packaged as MSIX for Store distribution.
- Communicate with ARIA services over authenticated HTTPS APIs.
- Use Windows-supported secure credential storage; do not embed API keys or provider secrets in the app.
- Validate installation, update, signing, accessibility, and Store certification requirements.
- A direct EXE build may be offered separately only if it can be maintained and signed safely; Store distribution should use the package format required by current Microsoft policies.

### Google Play / Android

- Android application distributed as an Android App Bundle (AAB) for Google Play.
- APK builds may be generated for controlled testing or permitted direct distribution; Google Play production publishing normally uses AAB.
- Use Android-supported secure storage and platform permission prompts.
- Request only permissions needed for a feature, and explain them before use.
- Validate target SDK, app signing, privacy disclosures, data safety declarations, content rating, and Play policy compliance before submission.

## Release pipeline

- Maintain separate build configurations for web, Windows, and Android.
- Build and test each target in CI.
- Keep signing keys and secrets in protected release infrastructure, never in Git.
- Produce versioned artifacts and release notes.
- Use internal/test tracks before public availability.
- Roll out gradually and monitor crashes, latency, and service costs.
- Provide a way to disable a problematic feature remotely without requiring an emergency client release.

## Subscription consistency

Free, Plus, Pro, and Ultra entitlements must be consistent across web, Microsoft Store, and Google Play. Before implementing checkout, decide how subscriptions purchased on each platform are recognized on other platforms and comply with each store's current billing rules. Do not assume one checkout flow can be reused unchanged everywhere.

Display prices, renewals, cancellation, refunds, and platform billing disclosures according to the purchase channel. No billing integration is enabled by this document.

## Release gates

1. Web MVP and account/security review.
2. Windows desktop client and packaged test build.
3. Android client and internal testing build.
4. Cross-platform entitlement, connector, and account-sync tests.
5. Accessibility, privacy, security, and store-policy review.
6. Adult/guardian review for account ownership, developer registrations, contracts, billing, and public launch because the project owner is under 18.
7. Store submissions and staged public release only after all gates pass.

## Important limits

A Store listing, APK, or website is a distribution channel—not proof that every ARIA capability runs locally. Expensive model inference, large builds, and some agent tasks may run on a server or require an explicitly configured provider. The product must disclose connectivity requirements, usage limits, and any external provider costs.
