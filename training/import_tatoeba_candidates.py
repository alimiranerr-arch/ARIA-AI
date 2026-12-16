"""Turn a local Tatoeba detailed sentence export into unapproved candidates.

This tool performs no download and never marks records approved. A person must
review each candidate and fill its approval, reviewer, and review-date fields
before prepare_data will accept it.
"""
from __future__ import annotations

import argparse
import csv
from datetime import date
import hashlib
import json
from pathlib import Path

LANGUAGES = {"tur": "tr", "eng": "en"}
TATOEBA_LICENSE = "CC BY 2.0 FR"
TATOEBA_LICENSE_URL = "https://creativecommons.org/licenses/by/2.0/fr/"
MAX_TEXT_CHARACTERS = 12_000


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def convert(input_path: Path, output_path: Path, export_date: str, limit_per_language: int) -> dict:
    try:
        parsed_date = date.fromisoformat(export_date)
    except ValueError as exc:
        raise ValueError("--export-date must use YYYY-MM-DD.") from exc
    if parsed_date.isoformat() != export_date:
        raise ValueError("--export-date must use YYYY-MM-DD.")
    if limit_per_language < 1:
        raise ValueError("--limit-per-language must be positive.")

    input_path = input_path.resolve(strict=True)
    output_path = output_path.resolve()
    if input_path == output_path:
        raise ValueError("Input export and candidate output must be different files.")
    source_hash = file_sha256(input_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    counts = {language: 0 for language in LANGUAGES.values()}
    skipped = {"malformed": 0, "unsupported_language": 0, "missing_attribution": 0, "empty_or_long": 0}
    seen_ids = set()

    with input_path.open("r", encoding="utf-8", newline="") as source, output_path.open(
        "w", encoding="utf-8", newline="\n"
    ) as output:
        reader = csv.reader(source, delimiter="\t")
        for row in reader:
            if not row or (len(row) == 1 and not row[0].strip()):
                continue
            if len(row) < 6:
                skipped["malformed"] += 1
                continue
            sentence_id, language_code = row[0].strip(), row[1].strip()
            language = LANGUAGES.get(language_code)
            if language is None:
                skipped["unsupported_language"] += 1
                continue
            if counts[language] >= limit_per_language:
                continue
            if not sentence_id.isdigit() or sentence_id in seen_ids:
                skipped["malformed"] += 1
                continue

            # The official detailed export has three trailing metadata fields:
            # contributor, date added, and date last modified. Joining the
            # middle fields preserves any literal tab contained in a sentence.
            text = " ".join(part.strip() for part in row[2:-3]).strip()
            contributor = row[-3].strip()
            if not contributor:
                skipped["missing_attribution"] += 1
                continue
            if not text or len(text) > MAX_TEXT_CHARACTERS:
                skipped["empty_or_long"] += 1
                continue

            seen_ids.add(sentence_id)
            record = {
                "text": text,
                "language": language,
                "source": f"Tatoeba sentence {sentence_id}",
                "source_url": f"https://tatoeba.org/en/sentences/show/{sentence_id}",
                "dataset_version": f"Tatoeba detailed export {export_date} SHA-256 {source_hash}",
                "license": TATOEBA_LICENSE,
                "license_url": TATOEBA_LICENSE_URL,
                "attribution": contributor,
                "training_permission_basis": (
                    "CANDIDATE ONLY: Tatoeba Terms of Use sections 6.2 and 6.5 describe "
                    "CC BY reuse/modification with author attribution. Confirm this "
                    "sentence's rights and the intended model use before approval."
                ),
                "reviewed_by": "",
                "review_date": "",
                "decision": "pending",
                "approved_for_training": False,
                "upstream_sources_reviewed": False,
            }
            output.write(json.dumps(record, ensure_ascii=False) + "\n")
            counts[language] += 1

    return {
        "source_export": str(input_path),
        "source_export_sha256": source_hash,
        "export_date": export_date,
        "candidate_records": counts,
        "skipped_records": skipped,
        "output": str(output_path),
        "approval_status": "pending; no record was approved",
        "limit_per_language": limit_per_language,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Locally downloaded Tatoeba detailed TSV export.")
    parser.add_argument("--output", type=Path, required=True, help="Candidate JSONL path outside Git-tracked source files.")
    parser.add_argument("--export-date", required=True, help="Date the Tatoeba export was downloaded (YYYY-MM-DD).")
    parser.add_argument("--limit-per-language", type=int, default=10_000)
    args = parser.parse_args()

    if not args.input.is_file():
        parser.error(f"Input file not found: {args.input}")
    try:
        report = convert(args.input, args.output, args.export_date, args.limit_per_language)
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("These candidates cannot pass prepare_data until a person reviews and approves each record.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
