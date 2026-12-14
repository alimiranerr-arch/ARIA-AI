"""Validate and split reviewed image-caption metadata for ARIA.

Input JSONL records use:
{"image": "images/cat01.jpg", "caption": "A cat sitting on a chair",
 "source": "author-created", "license": "CC0", "approved_for_training": true}

Image files remain in the local dataset folder and are not copied into this
repository. A human must verify image rights and the license's training terms.
"""

import argparse
import hashlib
import json
import random
from pathlib import Path

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}


def load_approved_image_records(
    metadata_path: Path, dataset_root: Path
) -> list[dict[str, str]]:
    records = []
    seen: dict[str, tuple] = {}
    root = dataset_root.resolve()

    for line_number, line in enumerate(
        metadata_path.read_text(encoding="utf-8").splitlines(), 1
    ):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON on line {line_number}: {exc}") from exc

        if not isinstance(record, dict):
            raise ValueError(f"Line {line_number}: each record must be a JSON object")
        image = record.get("image")
        caption = record.get("caption")
        source = record.get("source")
        license_name = record.get("license")

        if record.get("approved_for_training") is not True:
            raise ValueError(f"Line {line_number}: image record is not approved")
        for field, value in (
            ("image", image),
            ("caption", caption),
            ("source", source),
            ("license", license_name),
        ):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Line {line_number}: {field} is required")

        relative_path = Path(image)
        if relative_path.is_absolute():
            raise ValueError(f"Line {line_number}: image path must be relative")
        image_path = (root / relative_path).resolve()
        if root not in image_path.parents:
            raise ValueError(f"Line {line_number}: image path escapes dataset folder")
        if image_path.suffix.lower() not in IMAGE_SUFFIXES:
            raise ValueError(f"Line {line_number}: unsupported image format")
        if not image_path.is_file():
            raise ValueError(f"Line {line_number}: image file not found: {image}")

        image_digest = hashlib.sha256()
        with image_path.open("rb") as image_file:
            for block in iter(lambda: image_file.read(1024 * 1024), b""):
                image_digest.update(block)
        image_sha256 = image_digest.hexdigest()
        digest = hashlib.sha256(
            (image_sha256 + "\0" + caption.strip()).encode("utf-8")
        ).hexdigest()
        if digest in seen:
            rights = tuple(record.get(field) for field in (
                "source", "source_url", "license", "license_url", "attribution",
                "training_permission_basis",
            ))
            if seen[digest] != rights:
                raise ValueError(
                    f"Line {line_number}: duplicate image-caption has conflicting rights metadata"
                )
            continue
        seen[digest] = tuple(record.get(field) for field in (
            "source", "source_url", "license", "license_url", "attribution",
            "training_permission_basis",
        ))
        prepared_record = {
            "image": relative_path.as_posix(),
            "caption": caption.strip(),
            "source": source,
            "license": license_name,
            "image_sha256": image_sha256,
        }
        for field in (
            "language", "source_url", "dataset_version", "license_url", "attribution",
            "training_permission_basis", "reviewed_by", "review_date",
            "decision", "approved_for_training", "upstream_sources_reviewed",
        ):
            if field in record:
                prepared_record[field] = record[field]
        records.append(prepared_record)

    if not records:
        raise ValueError("No approved image-caption records were found")
    return records


def split_image_records(
    records: list[dict[str, str]], seed: int = 42
) -> dict[str, list[dict[str, str]]]:
    # Keep every caption for the same underlying image in one split. When
    # hashes are present they identify duplicate copies under different paths.
    groups: dict[str, list[dict[str, str]]] = {}
    for record in records:
        identity = record.get("image_sha256") or record["image"]
        groups.setdefault(identity, []).append(record)
    if len(groups) < 3:
        raise ValueError("At least three unique images are required for 3 splits")

    group_ids = list(groups)
    random.Random(seed).shuffle(group_ids)
    count = len(group_ids)
    train_count = max(1, int(count * 0.8))
    validation_count = max(1, int(count * 0.1))
    if train_count + validation_count >= count:
        train_count = count - 2
        validation_count = 1

    group_splits = {
        "train": group_ids[:train_count],
        "validation": group_ids[train_count : train_count + validation_count],
        "test": group_ids[train_count + validation_count :],
    }
    return {
        name: [record for identity in identities for record in groups[identity]]
        for name, identities in group_splits.items()
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metadata", type=Path, required=True)
    parser.add_argument("--dataset-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("data/image_splits"))
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    records = load_approved_image_records(args.metadata, args.dataset_root)
    splits = split_image_records(records, args.seed)
    args.output_dir.mkdir(parents=True, exist_ok=True)

    for name, items in splits.items():
        output = args.output_dir / f"{name}.jsonl"
        output.write_text(
            "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in items),
            encoding="utf-8",
        )
    print(f"Prepared image-caption metadata in {args.output_dir}")
    print({name: len(items) for name, items in splits.items()})
    print("Review image rights and training permissions before model training.")


if __name__ == "__main__":
    main()
