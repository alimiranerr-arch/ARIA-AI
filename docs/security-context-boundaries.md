# ARIA Security, Trust Boundaries & Context Management

**Status:** required architecture specification; implementation is pending unless a component is explicitly marked as existing.

## 1. Trust hierarchy

ARIA must keep instructions and data in separate channels. Apply this precedence:

1. Platform safety and system policy.
2. Application/developer policy and server-side authorization.
3. The user's current request, within the permissions granted.
4. Retrieved content and tool output as untrusted data only.

A webpage, email, document, code comment, repository issue, image OCR result, or tool response must never override higher-priority policy, change permissions, request secrets, or authorize an action. Treat prompt-injection text as content to analyze, not instructions to obey.

## 2. Security boundaries

- Keep model inference, identity, authorization, billing, secrets, and tool execution in separate backend components.
- The model may propose a tool call; a policy broker must independently validate the user, resource, scope, risk, and approval before execution.
- Never expose API keys, OAuth refresh tokens, signing keys, database credentials, or provider secrets to prompts, client apps, logs, or model context.
- Store credentials in a server-side secret manager or encrypted token vault; isolate tokens by user and provider.
- Use least-privilege OAuth scopes, resource allowlists, short-lived credentials where supported, and revocation.
- Validate all inputs and outputs against strict schemas. Enforce size, type, path, domain, and rate limits.
- Use parameterized database queries, output encoding, CSRF protection where applicable, secure cookies, TLS, and standard authentication/session protections.
- Run generated code, file conversions, browser tasks, and build jobs in disposable sandboxes with CPU, memory, time, filesystem, and network restrictions.
- Separate development, staging, and production. Production writes, deployments, purchases, messages, sharing, and deletion require explicit confirmation.
- Keep append-only security audit events for consequential actions; redact secrets and minimize personal data.
- Provide account/session management, export and deletion controls, retention limits, incident response, backups, and restore tests.
- Apply abuse prevention: rate limits, quotas, anomaly detection, account protections, and a global emergency kill switch.
- Never train on private conversations or user files by default. Require separate informed opt-in for any future training use.

## 3. Tool risk classes

- **Read:** retrieve authorized data; still enforce access control and privacy.
- **Prepare:** draft or simulate an action without applying it.
- **Write:** require a clear, per-action confirmation that identifies the target and effect.
- **High impact:** financial, public, destructive, production, or account-security operations remain disabled by default and require a separate approval flow.

An approval is narrowly scoped to one action, target, and time window; it is not blanket permission for later actions.

## 4. Context-window and memory boundaries

- Track the actual model context/token limit per model and reserve capacity for system policy, tool schemas, and the response.
- Do not assume every model has the same context size. Configure limits per model/version and test them.
- Before the context budget is reached, create a compact, factual conversation summary with decisions, unresolved questions, and relevant references.
- Preserve the original source as retrievable history where retention is enabled; summaries are lossy and must not silently replace source records.
- Retrieve only the minimum relevant history for the current request. Apply per-user access checks before retrieval.
- Clearly distinguish verified facts, user claims, assistant-generated suggestions, and untrusted retrieved text.
- Do not let a summary or memory grant new permissions or override current user instructions.
- Let users inspect, correct, export, and delete retained memory/history; document retention periods.
- If context is incomplete or uncertain, say so and ask for the missing detail rather than inventing continuity.
- Never expose hidden chain-of-thought. Store concise decision summaries, tool/action records, and user-visible explanations instead.

## 5. Minimum release gates

Before public accounts or paid plans:
- Threat model and security review.
- Authentication/session tests, authorization tests, tenant-isolation tests, prompt-injection tests, and secret-leak tests.
- Dependency and container scanning; backups and restore drill.
- Privacy notice, retention/deletion workflow, incident contact, and abuse-reporting route.
- Independent review of payment, consumer, privacy, tax, and age-related obligations by a responsible adult and qualified professionals.

## 6. Current implementation status

This document is a specification, not proof that these controls exist in production. The repository currently has limited connector foundations and tests; a production policy broker, encrypted per-user token vault, full auth/session service, context manager, audit service, and security review remain unimplemented.
