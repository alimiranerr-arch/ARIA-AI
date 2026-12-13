"""Prepare a source-grouped text dataset from the approved media JSONL export.

Input must come from VideoKnowledgeStore.export_approved_training_jsonl.
This script rechecks the approval/provenance fields and keeps source groups
together so segments from one video/audio source cannot leak across splits.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from typing import Any


REQUIRED = {
    "text", "source", "source_url", "source_id", "record_id", "domain",
    "dataset_version", "license", "license_url", "training_permission_basis",
    "reviewed_by", "review_date", "decision", "upstream_sources_reviewed",
    "approved_for_training",
}


def load_approved_records(path: Path) -> list[dict[str, Any]]:
    records = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSONL at line {line_number}") from exc
        if not isinstance(item, dict) or not REQUIRED.issubset(item):
            raise ValueError(f"Missing required provenance fields at line {line_number}")
        if (
            item["decision"] != "approved"
            or item["approved_for_training"] is not True
            or item["upstream_sources_reviewed"] is not True
            or not isinstance(item["text"], str) or not item["text"].strip()
            or not isinstance(item["source_id"], str) or not item["source_id"].strip()
            or not isinstance(item["record_id"], str) or not item["record_id"].strip()
            or not isinstance(item["training_permission_basis"], str) or not item["training_permission_basis"].strip()
            or not isinstance(item["reviewed_by"], str) or not item["reviewed_by"].strip()
        ):
            raise ValueError(f"Record at line {line_number} is not fully approved")
        records.append(item)
    if not records:
        raise ValueError("No approved media records were found")
    return records


def prepare_dataset(
    source: Path, output_dir: Path, *, validation_percent: int = 10
) -> dict[str, Any]:
    if type(validation_percent) is not int or not 1 <= validation_percent <= 40:
        raise ValueError("validation_percent must be between 1 and 40")
    records = load_approved_records(source)
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in records:
        groups[item["source_id"]].append(item)
    source_ids = sorted(groups)
    if len(source_ids) < 2:
        raise ValueError("At least two distinct approved sources are required for a source-isolated validation split")
    validation_ids = {
        source_id for source_id in source_ids
        if int(hashlib.sha256(source_id.encode("utf-8")).hexdigest()[:8], 16) % 100 < validation_percent
    }
    if not validation_ids:
        validation_ids = {source_ids[-1]}
    if len(validation_ids) == len(source_ids):
        validation_ids.remove(source_ids[0])
    train_items = [item for sid in source_ids if sid not in validation_ids for item in groups[sid]]
    validation_items = [item for sid in source_ids if sid in validation_ids for item in groups[sid]]
    if not train_items or not validation_items:
        raise ValueError("Could not create non-empty source-isolated train and validation splits")

    output_dir.mkdir(parents=True, exist_ok=True)
    train_text = "\n\n".join(item["text"].strip() for item in train_items) + "\n"
    validation_text = "\n\n".join(item["text"].strip() for item in validation_items) + "\n"
    (output_dir / "train.txt").write_text(train_text, encoding="utf-8")
    (output_dir / "validation.txt").write_text(validation_text, encoding="utf-8")
    manifest = {
        "format_version": 1,
        "source_jsonl": str(source),
        "records_total": len(records),
        "train_records": len(train_items),
        "validation_records": len(validation_items),
        "train_source_count": len(source_ids) - len(validation_ids),
        "validation_source_count": len(validation_ids),
        "train_source_ids": sorted({item["source_id"] for item in train_items}),
        "validation_source_ids": sorted(validation_ids),
        "dataset_versions": sorted({item["dataset_version"] for item in records}),
        "train_sha256": hashlib.sha256(train_text.encode("utf-8")).hexdigest(),
        "validation_sha256": hashlib.sha256(validation_text.encode("utf-8")).hexdigest(),
        "approved_records_only": True,
        "source_grouped_split": True,
        "training_started": False,
        "model_weights_updated": False,
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Approved media JSONL export")
    parser.add_argument("--output-dir", type=Path, default=Path("data/prepared/media"))
    parser.add_argument("--validation-percent", type=int, default=10)
    args = parser.parse_args()
    manifest = prepare_dataset(args.input, args.output_dir, validation_percent=args.validation_percent)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    print("Dataset prepared. No model training was started.")


if __name__ == "__main__":
    main()
