# Tatoeba text candidates for ARIA training

## What the source permits

Tatoeba's download page says its text exports are released under **CC BY 2.0 FR**; some sentences are additionally available under CC0. Its Terms of Use say submitted textual sentences use CC BY 2.0 FR by default and that reuse or modification requires crediting the sentence author. The license permits copying and adaptations subject to attribution. This makes the text export a plausible training source when those terms are followed; it is not a blanket license for audio or every other asset.

Tatoeba also says contributors are responsible for the rights in their sentences, that it cannot systematically check the whole corpus, and that translation accuracy is not professionally guaranteed. Treat imported lines as candidates: exclude suspected quotations, private or personal information, harmful material, and low-quality or incorrect translations. The current importer preserves each sentence ID, source URL, contributor name, export date, and export SHA-256, but intentionally leaves approval fields blank.

The dataset license does not settle whether a trained model checkpoint is a derivative work or what attribution must accompany checkpoint distribution. Keep any resulting checkpoint private for research until that question is separately reviewed. Do not reuse audio from the text export; each audio item has its own license.

## Prepare a candidate file

Download Tatoeba's **Detailed Sentences** text export yourself from the official downloads page. Keep it locally; do not commit the export. Use the date you downloaded that exact export:

    python -m training.import_tatoeba_candidates --input "C:\data\sentences_detailed.tsv" --output "data\tatoeba_candidates.jsonl" --export-date 2026-12-14 --limit-per-language 10000

The importer selects up to 10,000 English (eng) and 10,000 Turkish (tur) records in export order. This is a small, non-random candidate sample, not a balanced or representative corpus. It never approves records automatically. The JSONL includes the exact source-export hash and per-sentence author/source attribution.

Review the candidates and their individual records. Only after you have checked the relevant content and rights should you set reviewed_by, review_date, decision="approved", approved_for_training=true, and upstream_sources_reviewed=true. Keep the attribution and license fields unchanged. Then use the normal preparation and training commands in the root README; training rejects pending records and verifies the prepared split hashes.

## Official sources

- [Tatoeba downloads and license notes](https://tatoeba.org/en/downloads)
- [Tatoeba Terms of Use, sections 6.1–6.6](https://tatoeba.org/en/terms_of_use)
- [Creative Commons Attribution 2.0 France legal code](https://creativecommons.org/licenses/by/2.0/fr/legalcode)

This is a source review for project planning, not legal advice. The export and its contributor records do not guarantee that every line is free of third-party rights or suitable training content.
