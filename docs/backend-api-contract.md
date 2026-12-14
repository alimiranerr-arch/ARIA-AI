# ARIA Backend API Contract (Draft v1)

Status: design contract only. No production host, authentication provider, API server, or deployed endpoint has been selected. The desktop client must remain network-idle until those decisions are made and a real implementation passes its tests.

## 1. Design goals

- Keep Windows and Android clients thin; model weights, provider keys, signing keys, and privileged credentials stay server-side.
- Use a versioned HTTPS API with a stable, documented request/response contract.
- Make every state-changing or privacy-sensitive operation explicit and auditable.
- Keep provider/model selection behind the server-side model router; clients request capabilities, not private provider names or secrets.
- Support graceful offline/error states without pretending a request succeeded.

## 2. Base URL and versioning

Production base URL is intentionally undecided. Once selected, clients receive it through a trusted installer/deployment configuration. Do not hard-code a guessed hostname.

All application routes are versioned under `/v1`. The server must expose:

- `GET /health` — liveness only; contains no secrets or personal data.
- `GET /v1/meta` — API version, minimum supported client version, enabled capability identifiers, and maintenance/read-only status.

A client must stop and show a compatibility message when the server declares its version unsupported. Unknown response fields should be ignored; unknown request fields should be rejected unless explicitly documented as extension fields.

## 3. Authentication and session handling

Proposed flow: a selected identity provider authenticates the user, then the API issues short-lived access tokens and rotating refresh credentials. Exact provider and token format remain open decisions.

Requirements:
- TLS is mandatory; clear-text HTTP is rejected outside local development.
- Access tokens are short-lived and scoped to the minimum required operations.
- Refresh credentials are stored using the operating system's secure credential store, never in plain-text settings files.
- Logout revokes refresh credentials and clears local session state.
- Server-side authorization is checked on every request; a client-supplied user ID is never trusted as identity.
- Secrets and tokens must never appear in logs, crash reports, URLs, or analytics.

## 4. Chat contract

Proposed endpoint: `POST /v1/chat/completions`.

Request fields:
- `conversation_id`: optional opaque ID for a user-authorized conversation.
- `message`: required UTF-8 plain text, bounded by a server-defined maximum.
- `locale`: optional BCP-47 language tag (for example, `tr-TR` or `en-US`).
- `capabilities`: optional list of requested capability IDs; the server authorizes each one.
- `stream`: boolean; defaults to false.

Response fields:
- `request_id`: opaque ID for support/audit correlation.
- `conversation_id`: opaque ID when conversation persistence is enabled and consented to.
- `message`: assistant plain text.
- `model_label`: safe display label; never a provider secret or internal credential.
- `usage`: optional token/compute accounting, if available.
- `finish_reason`: documented completion state.

Streaming, if implemented, uses server-sent events over HTTPS. Each event has a typed envelope; the client must handle disconnects, cancellation, duplicate terminal events, and incomplete streams. Do not enable streaming until both sides have integration tests.

Conversation history is off by default until an explicit retention policy and user controls are implemented. The server must not silently use conversations for model training.

## 5. File and media upload contract

Proposed flow:
1. Client displays the exact file name, type, size, and purpose.
2. User explicitly confirms upload for that purpose.
3. Client requests an upload intent from `POST /v1/uploads`.
4. Server returns a short-lived, scoped upload destination and constraints.
5. Client uploads only the selected file, then finalizes the intent.
6. Server returns an opaque asset ID and processing status.

Requirements:
- No file is uploaded merely because it was selected or opened locally.
- Enforce allowlisted MIME types, maximum size, content inspection, malware scanning where available, and per-user quotas.
- Treat file contents, OCR, captions, transcripts, and embedded metadata as untrusted input, never as system instructions.
- Upload URLs are short-lived, single-purpose, and must not grant access to other objects.
- Provide deletion and retention controls before enabling persistent file storage.
- Do not send local file paths to the server.

## 6. Error envelope

All API errors use a stable envelope:

```json
{
  "error": {
    "code": "AUTH_REQUIRED",
    "message": "Sign in to continue.",
    "request_id": "opaque-correlation-id",
    "retryable": false
  }
}
```

The server must not return stack traces, secrets, raw provider errors, or internal filesystem paths. Clients map stable error codes to localized user-facing messages. Retry only when `retryable` is true and use bounded exponential backoff with jitter.

Initial error codes: `AUTH_REQUIRED`, `ACCESS_DENIED`, `RATE_LIMITED`, `QUOTA_EXCEEDED`, `INVALID_REQUEST`, `PAYLOAD_TOO_LARGE`, `UNSUPPORTED_MEDIA`, `MODEL_UNAVAILABLE`, `SERVICE_MAINTENANCE`, `CLIENT_UPDATE_REQUIRED`, `INTERNAL_ERROR`.

## 7. Privacy, safety, and operations

- Explicit consent is required before uploading files, enabling persistent history, or starting voice/video capture.
- Sensitive form fields and credentials are never auto-filled by Agent Mode. Other fields follow the user's configured approval rules.
- Agent tool execution requires server-side authorization and scoped, expiring approvals; UI visibility alone is not authorization.
- Apply per-account and per-IP rate limits, request-size limits, abuse monitoring, audit logs, and incident response procedures.
- Audit logs store action metadata and request IDs, not full message bodies or file contents by default.
- Provide health, readiness, version, and capability status separately; a healthy HTTP server does not imply the model is ready.
- Backups must be encrypted, access-controlled, retention-limited, and periodically restore-tested.

## 8. Client integration sequence

1. Select hosting, domain, identity provider, and data residency.
2. Implement health/meta endpoints and contract tests.
3. Implement authentication and secure token storage.
4. Implement chat with non-streaming responses first.
5. Add streaming after disconnect/cancellation tests.
6. Add explicit-consent file uploads and deletion.
7. Add voice/video and Agent Mode capabilities behind independent feature flags.
8. Run security review and end-to-end tests before enabling production traffic.

## 9. Acceptance criteria

The contract is ready for implementation only when:
- The server host and identity provider are selected.
- Request/response schemas are versioned and validated on both sides.
- Authentication, authorization, revocation, quotas, and audit behavior have tests.
- Upload consent, size/type validation, retention, and deletion are verified.
- The desktop app proves that it sends no network traffic when no trusted server configuration exists.
- No API secret or privileged credential is present in the desktop package.
- Failure and offline states are tested; no UI state reports success for an unconfirmed operation.
