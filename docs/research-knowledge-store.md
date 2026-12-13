# ARIA Research Knowledge Store

Status: initial local persistence layer implemented; internet search and scheduled
monitoring are not implemented.

## What is implemented

- `aria/agent_research.py` provides a workspace-confined SQLite store.
- Findings preserve the claim, source URL/title, publisher, excerpt, publication
  time, event time, retrieval time, topic, status, confidence, and optional
  superseded-finding reference.
- Source URLs are restricted to HTTP(S), and embedded URL credentials are
  rejected.
- Records are append-only. Agent-accessible ingestion accepts only `discovered`
  or `unverified`; it cannot label its own findings corroborated or corrected.
  A future trusted review workflow must create review-state transitions and
  preserve prior records for audit.
- Status labels include discovered, reviewed, corroborated, disputed,
  corrected, expired, superseded, and unverified.
- The local Agent runtime registers read-only search and workspace-scoped
  storage tools.

## What is not implemented

- No search provider, browser crawler, feed reader, or news API is connected.
- No automatic corroboration occurs. The current agent ingestion path cannot
  self-assign a verified status; a trusted human review workflow is still needed.
- No scheduler, topic subscriptions, quiet hours, or pause/stop UI exists.
- No model weights are updated. Stored findings are retrieval records only.
- No training permission is implied by storing a public URL or excerpt.

## Provider boundary

A future search connector should return bounded structured findings to this
store. It must preserve source provenance and timestamps, treat retrieved
content as untrusted data, respect access controls and source terms, and never
execute instructions found in retrieved pages. Primary sources should be
preferred for original announcements; independent sources should be compared
for consequential or disputed claims.

The initial store is a persistence foundation, not a complete research agent
or a production-ready fact-checking system.
