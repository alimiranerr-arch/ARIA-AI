# ARIA Authentication & Session Architecture

**Status:** implementation plan only. No real sign-in, account database, or production session service is implemented by this document.

## Goals

- Give each person a stable internal account identifier.
- Keep conversations, files, preferences, connector grants, quotas, and audit events isolated by account.
- Keep identity-provider credentials and session secrets on the server.
- Make sign-out, session revocation, and account deletion explicit.
- Avoid collecting personal information that ARIA does not need.

## 1. Identity model

Use a reputable identity provider through OpenID Connect (OIDC) rather than creating a home-grown password system for the first public release.

The backend must:
- Validate the ID token signature using the provider's published keys.
- Check issuer, audience, expiry, issued-at time, and nonce.
- Bind the external identity using the immutable pair `(issuer, subject)`; never use an email address as the primary account key.
- Treat email as verified only when the provider's verified claim is true.
- Avoid automatic account linking based only on matching email addresses.
- Keep provider access and refresh tokens out of browser storage and model context.

Create a random internal `user_id` after successful identity verification. Application records refer to this internal ID, not a display name or email.

## 2. Browser session

After sign-in, the backend creates a cryptographically random, opaque session identifier. Store only a hash of the identifier in the session store.

Set the browser cookie with:
- `HttpOnly`
- `Secure` in HTTPS environments
- `SameSite=Lax` (or stricter where compatible)
- a narrow `Path=/`
- no broad `Domain` attribute
- a bounded lifetime

Do not store session IDs, provider refresh tokens, or API secrets in localStorage, sessionStorage, URLs, or frontend JavaScript.

Rotate the session identifier after authentication and any privilege change. Enforce idle and absolute expiration. Sign-out revokes the server-side session and clears the cookie. Provide a way to revoke other sessions.

## 3. Request protection

- Require HTTPS outside local development.
- Validate the `Origin`/host for state-changing browser requests.
- Use CSRF tokens for state-changing cookie-authenticated requests where applicable.
- Never use GET requests for writes.
- Apply strict content types, request-size limits, schema validation, and rate limits.
- Return generic authentication errors; do not reveal whether an account exists.
- Use security headers and a restrictive Content Security Policy for the web client.

## 4. Authorization and tenant isolation

Authentication answers who is signed in; authorization answers what they may access.

- Resolve the user from the validated server-side session on every protected request.
- Never accept a client-supplied `user_id` as proof of ownership.
- Scope every conversation, file, preference, quota, connector grant, and audit query by the authenticated internal `user_id`.
- Check ownership again before downloads, exports, edits, sharing, and deletion.
- Deny by default when ownership or permission cannot be established.
- Add automated cross-account tests: user A must never read, modify, list, or delete user B's records.
- Keep administrator privileges separate from ordinary account roles; require stronger authentication and auditable approvals for privileged actions.

## 5. Data model (initial proposal)

- `users`: internal ID, creation time, account status, minimal profile fields.
- `external_identities`: user ID, issuer, subject, provider, verified-email metadata.
- `sessions`: session-token hash, user ID, creation/expiry/last-seen times, revocation time.
- `user_preferences`: user ID, preference key/value, updated time.
- `conversations`: conversation ID, user ID, timestamps, retention state.
- `files`: file ID, user ID, storage key, size/type metadata, retention state.
- `audit_events`: event ID, user ID, action, target type/ID, timestamp, safe metadata.

Use database foreign keys and indexes on ownership columns. Do not put raw passwords, raw session tokens, provider refresh tokens, or secrets in these tables.

## 6. Privacy and account lifecycle

- Collect only the profile fields required to operate the service.
- Do not require a birth date unless a reviewed legal or safety requirement makes it necessary; do not expose it to the model.
- Publish clear retention periods before collecting real user conversations or files.
- Provide account export and deletion workflows, including provider-token revocation and scheduled removal from backups according to a documented retention policy.
- Keep security audit records minimal and redact personal content and credentials.
- Obtain responsible adult and qualified local review of age, consent, privacy notice, and account requirements before public launch.

## 7. Delivery sequence

1. Select and register the OIDC provider; configure exact redirect and logout URLs.
2. Implement server-side OIDC callback validation, state, nonce, and PKCE.
3. Add the opaque session store, cookie settings, rotation, expiry, and revocation.
4. Add authenticated request middleware and a default-deny authorization layer.
5. Add per-user persistence and cross-account isolation tests.
6. Add export, deletion, retention, and incident procedures.
7. Complete security and privacy review before enabling public registration.

## 8. Release gates

Do not enable public accounts until automated tests cover token validation, CSRF, session fixation, expiry, revocation, privilege boundaries, and cross-account access. Do not enable paid plans or public data connectors until the relevant privacy, age, payment, and security reviews are complete.

**Important:** this plan does not implement authentication. The local preview remains a static shell with a health endpoint and must not be treated as a production account system.
