# Tatoeba Data Schema Proposal

**Status: design only — not approved for collection or model training.**

This document proposes how ARIA could preserve provenance and translation relationships if Tatoeba is later cleared for the intended use. It does not grant permission to download, redistribute, or train on the data. The source remains `needs_clarification` in `data/source-register.csv` until the license and intended use have been reviewed by a responsible adult and, where needed, a qualified legal adviser.

## Design goals

- Preserve the identity of each sentence and its language.
- Preserve original/translation relationships without flattening them into unrelated text.
- Keep attribution and license evidence attached to every record.
- Make each export reproducible.
- Prevent related translations from leaking across train, validation, and test splits.
- Exclude audio from this initial text-only proposal.

## Proposed sentence record

A normalized record should contain:

| Field | Meaning |
| --- | --- |
| `sentence_id` | Stable ID supplied by the source. |
| `language` | Source language code, retained exactly and mapped to a documented standard only in a separate field if needed. |
| `text` | Sentence text as supplied; no silent rewriting. |
| `author_attribution` | Attribution identifier/name supplied for the contributor, subject to data-minimization review. |
| `source_url` | Link to the source sentence or its source record, where available. |
| `license_id` | Record-level license classification when the source provides it; otherwise the documented default must be clearly marked as such. |
| `license_url` | URL to the applicable license text. |
| `export_snapshot` | Exact export date/time and source export identifier or filename. |
| `record_hash` | Hash of the normalized source record for integrity checks. |

Do not assume every sentence has an individual CC0 grant. The default CC BY 2.0 FR statement and any record-specific exception must remain distinguishable. A record must not be treated as CC0 merely because another record is.

## Translation relationship table

Store relationships separately rather than duplicating translated text into a single pair field:

| Field | Meaning |
| --- | --- |
| `sentence_id` | One endpoint of the relationship. |
| `related_sentence_id` | The other endpoint. |
| `relationship_type` | For example, `translation_link`; preserve source semantics where documented. |
| `source_file` | Exact export file from which the relationship was read. |

Treat relationships as a graph. Connected sentences should receive the same dataset split. If a connected component is too large or ambiguous, flag it for review rather than breaking it across splits.

## Export manifest

For every snapshot, record:

- Source name and official download page.
- Exact export date/time, filenames, and SHA-256 checksum for each input file.
- Parser version and schema version.
- Counts by language and relationship type.
- Counts of records with missing attribution, license, or relationship metadata.
- Any exclusions and the reason for each exclusion.
- Reviewer, review date, and decision status.

Never commit raw corpus exports or personal data to the public source repository. Keep raw inputs in appropriately controlled storage and publish only safe aggregate reports and schema documentation.

## Preparation and split rules

1. Parse sentence and relationship files independently.
2. Validate IDs, language codes, text presence, attribution, and license metadata.
3. Preserve source text exactly; normalization used for deduplication must not overwrite the original text.
4. Build connected components from translation relationships.
5. Assign each component wholly to train, validation, or test using a deterministic seed.
6. Check for exact duplicates across splits after grouping.
7. Report component counts and language balance for each split.
8. Stop the pipeline if required provenance fields are missing or if the license decision is not approved.

## Explicit exclusions

- Audio files and audio-derived data.
- Records whose provenance or applicable license cannot be established.
- Any data that requires bypassing access controls or source restrictions.
- Any record not covered by a documented approval for the intended use.

## Approval gate

Before collection or training, a responsible adult should review the current official Tatoeba terms, the exact export's license information, attribution obligations, and whether the intended model-training and distribution plan is permitted. A dataset card or repository label is not, by itself, independent legal clearance.

**Current decision: not approved. No Tatoeba data has been downloaded or added to ARIA's training corpus.**
