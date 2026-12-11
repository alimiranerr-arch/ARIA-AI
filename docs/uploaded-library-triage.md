# Uploaded Library Triage for ARIA

**Review date:** 2026-12-11  
**Purpose:** Separate ARIA project assets and potentially useful learning references from unrelated uploads. This is an inventory/triage note, not a training dataset.

## ARIA identity assets (design references, not model-training text)

The Library contains these ARIA-branded image assets:
- `Fütüristik ARIA A Logosu.png`
- `Neon Aria: Mor Than AI.png`
- `Futuristik ARIA Yapay Zeka Bannerı.png`

Use these as visual identity/design references for the ARIA website and documentation. Do not treat them as knowledge or training examples. Keep the selected logo/banner as the canonical brand assets after the project owner confirms which version is final.

## Reviewed learning reference

- `Yapıştırılan metin(20261211-150052).txt`: Turkish Blender Graph Editor API/operator reference (1,066 lines). Curated into `docs/blender-graph-editor-learning-guide.md`.
- `Yapıştırılan metin(20261211-150034).txt`: same byte size as the above and appears to be a duplicate; do not process twice without a content-hash comparison.

## Exclude from ARIA training for now

- Large generated insult/taunt phrase lists (including `1_milyon_yeni_farkli_hakaret.txt`, `ilk_20_milyon_500_bin_karakter.txt`, and `kalan_karakterler.txt`): highly repetitive, potentially abusive, and not a balanced or educational language corpus. Do not ingest as general pretraining or assistant-personality data. If humor/personality work is later needed, author a small, reviewed set of non-targeted, non-harassing examples instead.
- `HakoSupport_kufur_listesi_595.txt`: moderation/security reference for a separate support project, not ARIA training material.
- `Yapıştırılan markdown.md`: accessibility/HTML validation report for a separate web project, not general ARIA knowledge.
- `Yapıştırılan metin(7).txt`: appears to contain bundled browser compatibility package data copied from a local dependency tree, not a curated tutorial.
- `Yapıştırılan metin(9).txt`: appears to contain support-project code/debug excerpts and authentication handoff implementation details; unrelated to ARIA learning.
- `Yapıştırılan metin.txt`: appears to be a recursive file-path listing from a local dependency tree; not a knowledge source.
- HakoMat, HakoSupport, aquarium/game, school presentation, submarine/mechanical specification, ORVEX, and other project-specific uploads: keep separate from ARIA unless a clearly relevant, rights-cleared concept is deliberately extracted.

## Data handling rules

1. A file being uploaded does not make it an approved training source.
2. Preserve project separation; do not mix unrelated user projects into ARIA.
3. Do not ingest private messages, credentials, personal data, or raw debug logs.
4. Check source provenance, license, attribution, and training permission before corpus approval.
5. Prefer concise, reviewed, deduplicated lessons with examples and evaluation questions over huge repetitive dumps.
6. Treat brand images as design assets; treat documentation as reference material until licensing is verified.
7. This triage note does not mark any uploaded file as `approved_for_training=true`.

## Next useful source targets

Prioritize rights-cleared, versioned references for:
- Turkish and English language fundamentals
- Mathematics and worked reasoning examples
- Programming and software engineering
- Blender/3D modeling, materials, lighting, animation, and accessibility/design principles
- Vision/audio/video understanding benchmarks and small permitted examples

For each source, record title, creator, canonical URL, version/date, license, attribution requirements, training permission basis, reviewer, and approval status.
