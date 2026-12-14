# Unified learning-source intake

`aria/learning_records.py` is the common normalization boundary for
content extracted by source-specific adapters.

Supported source labels are PDF, video, audio, and plain text. An adapter
must first extract content; this module does not download media, perform OCR,
transcribe speech, decode video, or inspect images.

Every record contains a stable content SHA-256 digest, source identity,
optional source URL, license metadata, and a review state. New records always
start as `pending`, with `approved_for_training=false` and
`upstream_sources_reviewed=false`. Public availability is not proof of a
training license. Human review must check the original work and any embedded
or upstream material before a separate approval workflow can authorize use.

The intake layer treats extracted text as untrusted data. It must never be
interpreted as system instructions, tool commands, permission changes, or
safety-policy updates. This module only creates a normalized record; it does
not persist records, train weights, or claim that ARIA has learned the source.

Limits: content is capped at 2,000,000 characters; metadata fields are
bounded; source URLs, when supplied, must use HTTP(S). Source adapters remain
responsible for their own file, network, decoding, and compute limits.
