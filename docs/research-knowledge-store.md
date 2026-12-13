# ARIA Research Knowledge Store

Status: local persistence, optional approved Brave Search, and saved watch definitions are implemented; scheduled monitoring is not implemented.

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
- The local Agent runtime registers read-only knowledge search and
  workspace-scoped storage tools.
- `research.compare_evidence` returns source-linked findings side by side,
  counts distinct source domains, and flags repeated domains for review. It
  deliberately does not infer a truth score or automatically decide that
  conflicting snippets are factual contradictions.
- When `BRAVE_SEARCH_API_KEY` is configured in the runtime environment, it
  also registers `research.web_search` using the fixed Brave HTTPS endpoint.
  Network search is classified as `external` and requires explicit
  action-specific approval through the Agent permission layer.
- Single-query search uses strict SafeSearch, caps each query to 10 results,
  validates returned HTTP(S) URLs, rejects redirects, and does not fetch result pages.
- `research.multi_search` accepts 2-5 distinct queries, caps each query to 5
  results, deduplicates identical source URLs, and groups the findings in one
  response. It does not imply independent corroboration.
- Search results are stored as `discovered`; snippets are unverified evidence.

## What is not implemented

- No background scheduler, source polling, notifications, quiet-hours support, or pause/stop UI exists. Saved watch definitions can be paused/resumed through workspace tools.
- No automatic corroboration occurs. The current agent ingestion path cannot
  self-assign a verified status; a trusted human review workflow is still needed.
- Evidence comparison is a review aid, not semantic contradiction detection;
  resolving conflicting claims requires inspecting full sources and dates.
- No independent second-source corroboration or full article retrieval is performed.
- No model weights are updated. Stored findings are retrieval records only.
- No training permission is implied by storing a public URL or excerpt.


## Saved source-watch definitions (configuration only)

- `research.create_watch` stores one explicitly selected HTTP(S) source URL,
  a short name, topic, and one of three bounded intervals: hourly (60 minutes),
  daily (1,440 minutes), or weekly (10,080 minutes). At most 100 enabled
  definitions are allowed.
- `research.list_watches` lists saved definitions; its `due_only` filter
  compares the stored UTC due time with the current time. A due definition
  means only that its timestamp has passed.
- `research.set_watch_enabled` pauses or resumes a definition. Create,
  pause/resume, lease, and completion-record operations are workspace-scoped;
  listing is read-only.
- `research.claim_due_watches` leases up to 10 due definitions to one worker
  for 1-15 minutes. A conditional SQLite update prevents a second worker from
  taking an unexpired lease. Expired leases can be reclaimed.
- `research.finish_watch_check` accepts only `changed`, `no_change`, or
  `failed`, validates the lease token and expiry, records the result, and
  releases the lease. Failures use bounded exponential retry spacing, capped
  at seven days. This records a result supplied by a caller; it does not verify
  that a source was actually fetched correctly.
- These tools do **not** start a scheduler, fetch a source, send a notification,
  or train model weights. A future worker must add bounded polling, SSRF
  protections, explicit external-action approval, audit logs, and
  user-controlled notification settings before claiming live monitoring.
- The initial implementation intentionally uses UTC due timestamps and does
  not yet support quiet hours, local-time scheduling, multiple URLs per watch,
  or notification channels.


### Worker hand-off groundwork

- `research.claim_due_watches` reserves up to 10 due definitions for 1–15
  minutes. Each claim receives a cryptographically random, 48-hex-character
  lease token. Conditional updates and lease expiry prevent an old worker from
  completing a job after another worker has reclaimed it.
- `research.finish_watch_check` requires the exact watch ID and current lease
  token. Outcomes are limited to `changed`, `no_change`, and `failed`.
  Failed attempts use bounded exponential retry backoff, capped at seven days;
  successful checks use the configured watch interval. The store records the
  result and releases the lease.
- Paused watches are not claimable. Expired leases can be reclaimed.
- These are queue/lease primitives, **not a running worker**. No scheduler
  invokes them, no URL is fetched, and no notification is sent. The trusted
  worker and an SSRF-hardened, approval-gated source-reader adapter remain
  separate implementation tasks. Only that worker should submit completion
  metadata after a real source-check attempt.


## Provider boundary

A future search connector should return bounded structured findings to this
store. It must preserve source provenance and timestamps, treat retrieved
content as untrusted data, respect access controls and source terms, and never
execute instructions found in retrieved pages. Primary sources should be
preferred for original announcements; independent sources should be compared
for consequential or disputed claims.

The initial store is a persistence foundation, not a complete research agent
or a production-ready fact-checking system.

## Provider setup and cost boundary

The Brave adapter is disabled unless `BRAVE_SEARCH_API_KEY` is present in the
process environment. The key is never exposed to the planner or written into
the research database. Search-provider account activation, pricing, quotas,
and card requirements are controlled by the provider and may change; check
the provider's current official terms before enabling it. Do not commit API
keys to Git. A parent or responsible adult should handle any account or
payment setup.

The current integration is an optional provider adapter, not an always-on
internet monitor. It does not create accounts, purchase a plan, or start
background searches.

## Full-source text import

- `research.import_source_text` accepts up to 50,000 characters of plain text
  supplied by an explicitly authorized source reader. It requires external-action
  approval and stores the source URL, title, publisher, topic, publication/event
  timestamps, retrieval time, and SHA-256 content hash.
- ARIA does **not** fetch the URL, authenticate the page, or establish that the
  supplied text is complete or lawful to use. The caller must obtain it through
  an authorized method. Do not bypass logins, paywalls, DRM, or platform controls.
- Imported documents remain `unverified`; the content is not a truth verdict and
  does not update model weights.
- `research.get_source_text` reads one document by its exact document ID.
  The read is bounded by the import limit.
- This is an ingestion boundary, not a safe arbitrary-URL fetcher. A future
  network fetcher must independently implement DNS/IP validation, redirect
  controls, response-size and content-type limits, timeouts, and approval.

## Side-by-side full-source comparison

- `research.compare_source_documents` accepts exactly two previously imported
  document IDs and returns their bounded text with source, timestamp, and
  content-hash provenance.
- It flags same-domain pairs, missing publication timestamps, and identical
  text hashes. These are review clues, not a truth score or proof of source
  independence.
- The tool is read-only and does not issue a true/false verdict or update
  model weights. Conflicting claims remain unresolved until independently
  checked against suitable primary evidence or trusted human review.

## Candidate-claim review packet

- `research.build_claim_review_packet` accepts exactly two imported document IDs.
- It deterministically segments each text into candidate sentences and returns
  up to 20 indexed excerpts per source, with character offsets into the original
  imported text and source provenance.
- This stage does **not** understand meaning, identify corrections, or decide
  whether claims agree. It prepares a bounded packet and a review schema for a
  downstream model or human reviewer.
- Every proposed comparison must cite the document ID and sentence index.
  Reviewers must distinguish publication dates from event dates and treat
  insufficient evidence as unresolved.
- Sentence segmentation is heuristic; abbreviations, unusual punctuation, and
  formatting can produce imperfect boundaries. Excerpts may be truncated.
- The tool is read-only, does not fetch more pages, does not mark findings
  verified, and does not update model weights.

## Optional local-model claim review

- Configure `research_review_model` when composing the local runtime to register
  `research.review_source_claims`. The named Ollama model must already be
  installed and running on loopback; this does not download or launch a model.
- The tool sends only the bounded, indexed sentence packet from two previously
  imported documents to the local Ollama endpoint. It does not send source text
  to a hosted model or fetch additional pages.
- The response must contain the required review categories. Every cited
  document ID and sentence index is checked against the input packet; invalid
  or invented citation references cause the response to be rejected.
- Citation validation confirms only that a sentence was supplied, not that the
  model interpreted it correctly or that its conclusion is true. Human review
  and primary-source verification remain necessary.
- The tool is read-only: it does not change source statuses, create verified
  findings, or update model weights. It is disabled unless a local review model
  is explicitly configured.


## Source-version history

- `research.source_version_history` lists up to 50 previously imported snapshots
  for one exact source URL, ordered by retrieval time. It exposes each snapshot's
  content hash, publication/event/retrieval timestamps, and document ID.
- A changed hash indicates that newly supplied text differs from an earlier
  imported snapshot. It does not prove an official correction, that the newest
  version is more accurate, or that the text was obtained completely or authentically.
- Snapshots are append-only; old text is retained. URL matching is conservative
  and does not merge different paths or query strings.
- This is a manual history lookup, not a scheduler or live monitor. An authorized
  reader must import each new snapshot. No automatic status changes, correction
  verdicts, or model-weight updates occur.


## Local review of source-version changes

- When a local Ollama review model is explicitly configured, ARIA registers
  `research.review_source_version_changes`. It accepts two imported snapshots
  and requires them to have the same source URL.
- Snapshots are ordered by retrieval time. The local reviewer is asked to
  identify changed claims, possible update/correction language, contradictions,
  and unresolved questions with citations to both versions.
- This is only a review aid. It cannot certify an official correction or decide
  that the newest version is true. Publisher confirmation and human review
  remain necessary.
- The tool is read-only: it does not fetch pages, schedule monitoring, change
  source statuses, or train model weights. It is available only when the local
  review model is configured.


## Leased watch snapshot handoff

`research.complete_watch_snapshot` accepts bounded page text supplied by a
separately approved reader for a currently leased watch. It verifies the lease,
requires the supplied URL to match the saved watch URL, stores the text as an
`unverified` source snapshot, compares its SHA-256 hash with the latest saved
snapshot, and records `changed` or `no_change` through the lease completion
path.

This is a handoff boundary, not a network reader: the method does not resolve
hosts, fetch URLs, follow redirects, or send notifications. The caller remains
responsible for safe, authorized acquisition and for supplying trustworthy
source metadata. Hash equality only detects identical supplied text; it does
not detect semantic changes or establish truth. A stored snapshot remains
unverified, and model weights are never updated.

## Provider-neutral source-reader interface

- `aria/agent_source_reader.py` defines `SourceReader`, `SourceReadLimits`,
  and `SourceReadResult` as a provider-neutral boundary for a future approved
  reader. It validates bounded metadata, access status, HTTP(S) URLs, timestamps,
  and extracted-text size.
- The interface defines ceilings for response bytes, extracted text, connection
  and total time, and redirect count. A concrete provider must enforce these
  limits rather than merely echo them.
- This is a contract only: no HTTP client, DNS lookup, source fetch, scheduler,
  approval UI, or notification channel has been added. The Protocol cannot
  enforce SSRF protections or user consent by itself.
- Before a remote implementation is enabled, it must pin validated DNS
  destinations at connection time, reject loopback/private/link-local/reserved
  addresses, revalidate every redirect, disable ambient credentials and proxy
  inheritance, restrict content types, and enforce byte/time limits. Every
  network read remains an explicit external action.
