"""Prepare a document-level, license-reviewed ARIA text dataset.

Each JSONL record must include text, language (tr/en/mixed), source, source_url,
dataset_version, license, license_url, reviewed_by, review_date,
decision="approved", and approved_for_training=true. These fields record a
human review; this script does not determine whether a license permits training.
"""
import argparse
from datetime import date
import hashlib
import json
import random
import re
from pathlib import Path
from urllib.parse import urlparse

REQUIRED_METADATA = (
    "language", "source", "source_url", "dataset_version", "license",
    "license_url", "training_permission_basis", "reviewed_by", "review_date",
)
VALID_LANGUAGES = {"tr", "en", "mixed"}
REVIEW_FLAGS = ("upstream_sources_reviewed",)
MIN_RECOMMENDED_DOCUMENT_CHARACTERS = 20


def _validate_https_url(value: str, field: str, line_number: int) -> None:
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError(f"Line {line_number}: {field} must be a valid HTTPS URL")


def load_approved_documents(path: Path) -> list[dict[str, str]]:
    documents = []
    seen = set()
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON on line {line_number}: {exc}") from exc
        if not isinstance(record, dict):
            raise ValueError(f"Line {line_number}: each record must be a JSON object")
        text = record.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"Line {line_number}: text must be a non-empty string")
        for field in REQUIRED_METADATA:
            value = record.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Line {line_number}: {field} is required")
        if record["language"].strip() not in VALID_LANGUAGES:
            raise ValueError(f"Line {line_number}: language must be tr, en, or mixed")
        source_kind = record.get("source_kind", "remote_video")
        source_url = record["source_url"].strip()
        if source_kind == "local_video":
            parsed_source = urlparse(source_url)
            if (
                parsed_source.scheme != "local" or parsed_source.netloc != "video"
                or not parsed_source.path.startswith("/")
                or not isinstance(record.get("source_id"), str)
                or not record["source_id"].strip()
            ):
                raise ValueError(
                    f"Line {line_number}: local video sources need a local://video URI and source_id"
                )
        elif source_kind == "remote_video":
            _validate_https_url(source_url, "source_url", line_number)
        else:
            raise ValueError(f"Line {line_number}: source_kind must be remote_video or local_video")
        _validate_https_url(record["license_url"].strip(), "license_url", line_number)
        review_date = record["review_date"].strip()
        try:
            parsed_review_date = date.fromisoformat(review_date)
            if parsed_review_date.isoformat() != review_date:
                raise ValueError("Date must use the exact YYYY-MM-DD format")
        except ValueError as exc:
            raise ValueError(
                f"Line {line_number}: review_date must use YYYY-MM-DD format"
            ) from exc
        version = record["dataset_version"].strip().lower()
        if version in {"main", "latest", "not pinned", "unknown", "n/a"}:
            raise ValueError(
                f"Line {line_number}: dataset_version must identify a fixed version"
            )
        if record.get("decision") != "approved":
            raise ValueError(f"Line {line_number}: decision must be exactly 'approved'")
        if record.get("upstream_sources_reviewed") is not True:
            raise ValueError(
                f"Line {line_number}: upstream_sources_reviewed must be true"
            )
        if record.get("approved_for_training") is not True:
            raise ValueError(
                f"Line {line_number}: record must be reviewed and set "
                "approved_for_training=true"
            )
        clean_text = text.strip()
        digest = hashlib.sha256(clean_text.encode("utf-8")).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        documents.append({
            "text": clean_text,
            **{field: record[field].strip() for field in REQUIRED_METADATA},
            **{field: record[field] for field in REVIEW_FLAGS},
            **{
                field: record[field]
                for field in (
                    "source_kind", "source_id", "source_ref", "record_id",
                    "domain", "timestamp_seconds",
                )
                if field in record
            },
        })
    if not documents:
        raise ValueError("No approved documents were found")
    return documents


def summarize_duplicates(path: Path) -> dict:
    """Measure exact duplicate text records after trimming outer whitespace."""
    seen = set()
    total_records = 0
    duplicate_records = 0
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        record = json.loads(line)
        clean_text = record["text"].strip()
        digest = hashlib.sha256(clean_text.encode("utf-8")).hexdigest()
        total_records += 1
        if digest in seen:
            duplicate_records += 1
        else:
            seen.add(digest)
    unique_records = total_records - duplicate_records
    return {
        "input_record_count": total_records,
        "unique_text_count": unique_records,
        "duplicate_record_count": duplicate_records,
        "duplicate_percent": round(
            duplicate_records * 100 / total_records, 2
        ) if total_records else 0.0,
        "method": "exact text match after trimming outer whitespace",
    }


def summarize_dataset(documents: list[dict[str, str]]) -> dict:
    language_breakdown = {
        language: {"documents": 0, "characters": 0, "words": 0, "document_percent": 0.0, "character_percent": 0.0, "word_percent": 0.0}
        for language in sorted(VALID_LANGUAGES)
    }
    total_characters = 0
    total_words = 0
    short_document_count = 0
    for document in documents:
        language = document["language"]
        characters = len(document["text"])
        words = len(re.findall(r"\b\w+\b", document["text"], flags=re.UNICODE))
        language_breakdown[language]["documents"] += 1
        language_breakdown[language]["characters"] += characters
        language_breakdown[language]["words"] += words
        total_characters += characters
        total_words += words
        if characters < MIN_RECOMMENDED_DOCUMENT_CHARACTERS:
            short_document_count += 1
    count = len(documents)
    for stats in language_breakdown.values():
        stats["document_percent"] = round(stats["documents"] * 100 / count, 2)
        stats["character_percent"] = round(stats["characters"] * 100 / total_characters, 2)
        stats["word_percent"] = (
            round(stats["words"] * 100 / total_words, 2) if total_words else 0.0
        )
    return {
        "document_count": count,
        "character_count": total_characters,
        "word_count": total_words,
        "average_characters_per_document": round(total_characters / count, 2),
        "short_document_count": short_document_count,
        "short_document_threshold_characters": MIN_RECOMMENDED_DOCUMENT_CHARACTERS,
        "language_document_counts": {
            language: stats["documents"]
            for language, stats in language_breakdown.items()
        },
        "language_breakdown": language_breakdown,
    }


def split_documents(
    documents: list[dict[str, str]], seed: int = 42
) -> dict[str, list[dict[str, str]]]:
    """Split by source URL so records from one video cannot leak across splits."""
    groups: dict[str, list[dict[str, str]]] = {}
    for document in documents:
        source_key = document.get("source_url")
        if not isinstance(source_key, str) or not source_key.strip():
            raise ValueError("Every document needs a source_url for leakage-safe splitting")
        groups.setdefault(source_key.strip(), []).append(document)
    if len(groups) < 3:
        raise ValueError(
            "At least three distinct source URLs are required for train/validation/test splits"
        )

    rng = random.Random(seed)
    source_keys = list(groups)
    rng.shuffle(source_keys)
    # Keep every source intact. Assign one source to each split first, then
    # greedily place remaining sources into the split furthest below its target.
    source_keys.sort(key=lambda key: len(groups[key]), reverse=True)
    total = len(documents)
    targets = {
        "train": total * 0.8,
        "validation": total * 0.1,
        "test": total * 0.1,
    }
    splits: dict[str, list[dict[str, str]]] = {
        "train": [],
        "validation": [],
        "test": [],
    }
    for index, source_key in enumerate(source_keys):
        if index == 0:
            destination = "train"
        elif index == 1:
            destination = "validation"
        elif index == 2:
            destination = "test"
        else:
            destination = max(
                splits,
                key=lambda name: targets[name] - len(splits[name]),
            )
        splits[destination].extend(groups[source_key])
    return splits


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Reviewed JSONL file")
    parser.add_argument("--output-dir", type=Path, default=Path("data/prepared"))
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    documents = load_approved_documents(args.input)
    splits = split_documents(documents, args.seed)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "seed": args.seed,
        "dataset_quality": summarize_dataset(documents),
        "duplicate_analysis": summarize_duplicates(args.input),
        "document_counts": {name: len(items) for name, items in splits.items()},
        "documents": [],
    }
    for split_name, items in splits.items():
        output_path = args.output_dir / f"{split_name}.txt"
        output_text = "\n\n".join(item["text"] for item in items) + "\n"
        output_path.write_text(output_text, encoding="utf-8")
        for item in items:
            manifest["documents"].append({
                "split": split_name,
                **{field: item[field] for field in REQUIRED_METADATA},
                **{field: item[field] for field in REVIEW_FLAGS},
                **{
                    field: item[field]
                    for field in (
                        "source_kind", "source_id", "source_ref", "record_id",
                        "domain", "timestamp_seconds",
                    )
                    if field in item
                },
                "sha256": hashlib.sha256(item["text"].encode("utf-8")).hexdigest(),
            })
    manifest_path = args.output_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Prepared dataset in {args.output_dir}")
    print(f"Dataset quality: {manifest['dataset_quality']}")
    print(f"Document counts: {manifest['document_counts']}")
    print("Human review is recorded, but legal permission must still be verified.")


if __name__ == "__main__":
    main()
