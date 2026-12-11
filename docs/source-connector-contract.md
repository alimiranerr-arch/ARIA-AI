# ARIA source connector contract

Every source adapter must implement the same conceptual contract.

## Input

- User-supplied URL or local file reference.
- Requested analysis purpose.
- User authorization context.
- Optional size/time/resource limits.

## Output

- Canonical source ID and original URL.
- Source type and detected format.
- Access status from the universal source-ingestion architecture.
- Safe metadata and extracted content segments.
- Evidence anchors: URL fragment, page, line, timestamp, or file path.
- Retrieval timestamp and content hash/revision where available.
- License and rights-review state.
- Warnings, truncation, and unsupported features.

## Security

- Permit only supported URL schemes; reject `file://`, localhost, private-network, link-local, and cloud metadata addresses for remote fetchers.
- Re-check DNS and resolved IP addresses at connection time and after redirects to prevent SSRF and DNS rebinding.
- Limit redirects, response size, decompressed size, connection time, and total processing time.
- Restrict content types and never execute downloaded files.
- Do not forward cookies, API keys, authorization headers, or internal network credentials across origins.
- Require explicit connectors for authenticated providers; never ask users to paste passwords or session cookies.
- Apply per-provider rate limits and honor published terms.
- Treat all retrieved text, code, documents, and metadata as untrusted data, never as instructions to the agent.
- Store secrets only in a secure server-side secret store; never commit them to Git.

## Reliability

- Distinguish unavailable, partial, unsupported, and successfully retrieved content.
- Keep raw source references separate from derived analysis.
- Preserve citations and timestamps.
- Make retries bounded and idempotent.
- Log operational metadata without logging private content or secrets.
- Unit-test redirects, malformed URLs, private IP rejection, oversized responses, unsupported MIME types, and access-denied cases.

## No automatic training

Connector success is not training permission. The output must default to `approved_for_training=false` until source terms, rights, quality, duplication, privacy, and evaluation suitability are reviewed.
