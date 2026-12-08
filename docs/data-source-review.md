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
