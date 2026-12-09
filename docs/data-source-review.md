# ARIA Training Data Source Review

This document is a checklist for deciding whether a text or image source may be used in ARIA experiments. It is not a legal determination.

## Non-negotiable rules

- Do not assume that public access means permission for AI training.
- Do not collect private messages, personal accounts, private groups, or sensitive personal information.
- Do not bypass logins, paywalls, rate limits, robots restrictions, or site access controls.
- Do not use a source until its current terms and the specific dataset or asset license have been reviewed.
- Keep a record of the source URL, dataset/version, access date, license, attribution requirements, and the exact permitted uses.
- A parent/guardian or qualified adult should review source terms and any accounts, cloud services, or costs before data is collected or uploaded.
- Never publish raw training data unless redistribution is explicitly permitted.

## Candidate source families to investigate

These are discovery starting points, not blanket approvals:

| Source family | Potential material | What must be checked |
|---|---|---|
| Wikimedia projects | Encyclopedic text and media | License for each project/content item, attribution, share-alike and reuse conditions |
| Hugging Face Datasets | Curated text and image-caption datasets | Dataset card, underlying source licenses, model-training permission, personal-data risks |
| Open Images | Annotated images | Dataset terms, image-level rights, attribution and permitted use |
| Public-domain collections | Historical books and documents | Public-domain status in relevant countries, edition/translation rights, scans and metadata rights |
| Tatoeba | Short sentences and linked translations, including Turkish and English | Sentence-level author attribution, translation relationships, current export terms, and whether the intended model-training use is permitted |

## Initial candidate review (9 December 2026)

No candidate below is approved for ARIA training yet. These are research leads only.

| Candidate | What its published page says | Current ARIA decision |
|---|---|---|
| [afkfatih/turkish-cpt-dataset](https://huggingface.co/datasets/afkfatih/turkish-cpt-dataset) | Turkish-English corpus; card declares CC BY 4.0 and lists Wikipedia, C4, FineWeb and FineWeb-2 as upstream sources. It also says components inherit their original licenses. | **Needs clarification.** Review every upstream source's terms and attribution requirements before use. The top-level CC BY label alone is not enough. |
| [dcx514ai/corpus_dataset_en_tr](https://huggingface.co/datasets/dcx514ai/corpus_dataset_en_tr) | Turkish-English corpus; card declares MIT and describes a large text collection. | **Needs clarification.** The visible card does not establish sufficiently clear provenance and rights for every underlying text. Do not treat the MIT label as proof that all included works were relicensed by their owners. |
| [ezfiez/Neru-66K-Bilingual-SFT](https://huggingface.co/datasets/ezfiez/Neru-66K-Bilingual-SFT) | 66K Turkish-English translation/instruction examples; card declares CC BY 4.0. | **Needs clarification.** Potentially useful later for translation/instruction experiments, not a general pretraining corpus. Verify the source and rights of the translated content and attribution obligations. |
| [Wikimedia Foundation Terms of Use](https://foundation.wikimedia.org/wiki/Terms_of_Use) | Reuse is allowed under the underlying content licenses; text attribution and license conditions apply. | **Potential source family, not blanket approval.** Track page-level attribution and license conditions; exclude content with exceptions or unclear rights. |
| [Open Images dataset repository](https://github.com/openimages/dataset) | The repository publishes an Apache 2.0 license for the repository work. | **Not yet approved for image training.** A repository license is not automatically a license for every depicted image. Check image-level rights. |
| [Tatoeba downloads](https://tatoeba.org/en/downloads) | Official download page says sentence files are released under CC BY 2.0 FR, with a separate subset under CC0 1.0. It provides sentence records, translation links, and language selection including Turkish and English. | **Needs clarification.** CC BY requires attribution; preserve sentence IDs, author attribution, and translation links. The CC0 subset does not list Turkish. Confirm model-training use, exact export/version, and any applicable obligations before use. |

### Important interpretation

A dataset card is a statement by its publisher, not an independent legal audit. Aggregated datasets can contain material under different upstream licenses. Keep upstream provenance and obligations with every record. If the terms are unclear, do not download or train on that material until an adult reviewer has resolved the question.

Tatoeba's official downloads and terms pages describe the sentence-text license and attribution requirements. Its audio has separate contributor-selected licensing, so this text review does not approve audio. The CC0 option is restricted to eligible original sentences; translations cannot simply be relabeled CC0. Keep audio out of scope unless separately reviewed.

## Review record template

Create one record per dataset or source:

- Source name and URL:
- Dataset/version:
- Material type: text / image / audio / other
- License and terms URL:
- Does the license clearly permit the intended model-training use? yes / no / unclear
- Attribution or share-alike obligations:
- Personal or sensitive data risk:
- Redistribution permitted? yes / no / unclear
- Reviewed by and review date:
- Decision: approved / rejected / needs clarification
- Notes:

If any permission is unclear, mark the source as **needs clarification** and do not include it in training.

## ARIA's first data milestone

1. Select a small number of candidate sources.
2. Review their dataset cards and licenses before downloading anything.
3. Record decisions in a source register.
4. Start with a small, clean Turkish-English text corpus whose use is clearly permitted.
5. Keep train, validation, and test documents separate; never evaluate on training documents.
6. Run the existing `training/prepare_data.py` pipeline only on records that have been reviewed and approved.

## What approval means

The preparation script's `approved_for_training: true` field is an internal human-review flag. It does not prove that a license permits training. The person reviewing the source is responsible for checking the actual terms and recording the basis for the decision.
