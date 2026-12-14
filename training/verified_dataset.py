"""Validate the provenance manifest emitted by prepare_data before model use."""
from __future__ import annotations

from datetime import date
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlparse

SPLITS = ("train", "validation", "test")
REQUIRED_METADATA = (
    "language", "source", "source_url", "dataset_version", "license",
    "license_url", "attribution", "training_permission_basis", "reviewed_by", "review_date",
)


def sha256_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
            size += len(block)
    return digest.hexdigest(), size


def verify_prepared_dataset(manifest_path: Path) -> dict:
    """Verify split bytes and human-review provenance; return manifest metadata.

    This checks the preparation pipeline's records, not whether a license claim
    is legally correct. That still requires a human source review.
    """
    manifest_path = manifest_path.resolve(strict=True)
    try:
        raw = manifest_path.read_bytes()
        manifest = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read prepared dataset manifest: {exc}") from exc
    if not isinstance(manifest, dict) or manifest.get("schema_version") != 1:
        raise ValueError("Manifest must use the supported schema_version 1.")

    split_files = manifest.get("split_files")
    if not isinstance(split_files, dict) or set(split_files) != set(SPLITS):
        raise ValueError("Manifest must describe train, validation, and test files.")
    documents = manifest.get("documents")
    if not isinstance(documents, list) or not documents:
        raise ValueError("Manifest has no prepared document records.")

    counts = {name: 0 for name in SPLITS}
    seen_hashes = set()
    for index, document in enumerate(documents, 1):
        if not isinstance(document, dict):
            raise ValueError(f"Manifest document {index} must be an object.")
        split = document.get("split")
        if split not in counts:
            raise ValueError(f"Manifest document {index} has an invalid split.")
        for field in REQUIRED_METADATA:
            value = document.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Manifest document {index} is missing {field}.")
        if document.get("decision") != "approved":
            raise ValueError(f"Manifest document {index} is not approved.")
        if document.get("approved_for_training") is not True:
            raise ValueError(f"Manifest document {index} is not approved for training.")
        if document.get("upstream_sources_reviewed") is not True:
            raise ValueError(f"Manifest document {index} lacks upstream source review.")
        if document["language"] not in {"tr", "en", "mixed"}:
            raise ValueError(f"Manifest document {index} has an invalid language label.")
        try:
            if date.fromisoformat(document["review_date"]).isoformat() != document["review_date"]:
                raise ValueError("date is not canonical")
        except ValueError as exc:
            raise ValueError(f"Manifest document {index} has an invalid review date.") from exc
        for field in ("source_url", "license_url"):
            parsed = urlparse(document[field])
            if parsed.scheme != "https" or not parsed.netloc:
                raise ValueError(f"Manifest document {index} has an invalid {field}.")
        digest = document.get("sha256")
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError(f"Manifest document {index} has an invalid text hash.")
        if digest in seen_hashes:
            raise ValueError("Manifest contains duplicate document text across splits.")
        seen_hashes.add(digest)
        counts[split] += 1

    declared_counts = manifest.get("document_counts")
    if declared_counts != counts:
        raise ValueError("Manifest split counts do not match its document records.")

    root = manifest_path.parent
    verified_files = {}
    for split in SPLITS:
        entry = split_files[split]
        if not isinstance(entry, dict):
            raise ValueError(f"Manifest {split} file entry must be an object.")
        name = entry.get("file")
        if not isinstance(name, str) or Path(name).name != name or not name.endswith(".txt"):
            raise ValueError(f"Manifest {split} filename must be a local .txt file.")
        path = (root / name).resolve(strict=True)
        if path.parent != root:
            raise ValueError("Prepared split files must remain beside their manifest.")
        if not path.is_file():
            raise ValueError(f"Prepared {split} file is missing.")
        actual_hash, actual_size = sha256_file(path)
        if entry.get("sha256") != actual_hash or entry.get("byte_count") != actual_size:
            raise ValueError(f"Prepared {split} file does not match its manifest hash.")
        if entry.get("document_count") != counts[split]:
            raise ValueError(f"Prepared {split} file count does not match its manifest.")
        verified_files[split] = path

    return {
        "manifest": manifest,
        "manifest_sha256": hashlib.sha256(raw).hexdigest(),
        "files": verified_files,
        "file_hashes": {name: split_files[name]["sha256"] for name in SPLITS},
    }
