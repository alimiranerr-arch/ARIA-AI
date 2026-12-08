"""Prepare a document-level, license-reviewed ARIA text dataset.

Input is JSONL with one object per document:
{"text": "...", "source": "...", "license": "...", "approved_for_training": true}

Only explicitly reviewed records are accepted. This script does not determine
whether a license permits model training; a human must verify that first.
Generated dataset files and manifests should be kept out of public Git repos
unless their licenses and redistribution terms explicitly permit publication.
"""

import argparse
import hashlib
import json
import random
from pathlib import Path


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

        text = record.get("text")
        source = record.get("source")
        license_name = record.get("license")
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"Line {line_number}: text must be a non-empty string")
        if not isinstance(source, str) or not source.strip():
            raise ValueError(f"Line {line_number}: source is required")
        if not isinstance(license_name, str) or not license_name.strip():
            raise ValueError(f"Line {line_number}: license is required")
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
        documents.append(
            {"text": clean_text, "source": source, "license": license_name}
        )

    if not documents:
        raise ValueError("No approved documents were found")
    return documents


def split_documents(
    documents: list[dict[str, str]], seed: int = 42
) -> dict[str, list[dict[str, str]]]:
    if len(documents) < 3:
        raise ValueError("At least three unique documents are required for 3 splits")

    shuffled = list(documents)
    random.Random(seed).shuffle(shuffled)
    count = len(shuffled)
    train_count = max(1, int(count * 0.8))
    validation_count = max(1, int(count * 0.1))
    if train_count + validation_count >= count:
        train_count = count - 2
        validation_count = 1

    return {
        "train": shuffled[:train_count],
        "validation": shuffled[train_count : train_count + validation_count],
        "test": shuffled[train_count + validation_count :],
    }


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
        "document_counts": {name: len(items) for name, items in splits.items()},
        "documents": [],
    }
    for split_name, items in splits.items():
        output_path = args.output_dir / f"{split_name}.txt"
        output_text = "\n\n".join(item["text"] for item in items) + "\n"
        output_path.write_text(output_text, encoding="utf-8")
        for item in items:
            manifest["documents"].append(
                {
                    "split": split_name,
                    "source": item["source"],
                    "license": item["license"],
                    "sha256": hashlib.sha256(
                        item["text"].encode("utf-8")
                    ).hexdigest(),
                }
            )

    manifest_path = args.output_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Prepared dataset in {args.output_dir}")
    print(f"Document counts: {manifest['document_counts']}")
    print("Review every source/license before training or redistribution.")


if __name__ == "__main__":
    main()
