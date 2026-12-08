import hashlib
import json

import pytest

from training.prepare_image_data import (
    load_approved_image_records,
    split_image_records,
)


def test_image_records_require_existing_local_image_and_approval(tmp_path):
    image = tmp_path / "cat.jpg"
    image.write_bytes(b"test image placeholder")
    metadata = tmp_path / "images.jsonl"
    record = {
        "image": "cat.jpg",
        "caption": "A cat sitting on a chair",
        "source": "author-created",
        "license": "CC0",
        "approved_for_training": True,
    }
    metadata.write_text(json.dumps(record), encoding="utf-8")

    records = load_approved_image_records(metadata, tmp_path)
    assert len(records) == 1
    assert records[0]["image"] == "cat.jpg"
    assert records[0]["image_sha256"] == hashlib.sha256(b"test image placeholder").hexdigest()


def test_image_records_reject_unapproved_data(tmp_path):
    image = tmp_path / "cat.jpg"
    image.write_bytes(b"test image placeholder")
    metadata = tmp_path / "images.jsonl"
    record = {
        "image": "cat.jpg",
        "caption": "A cat",
        "source": "unknown",
        "license": "unknown",
        "approved_for_training": False,
    }
    metadata.write_text(json.dumps(record), encoding="utf-8")

    with pytest.raises(ValueError, match="not approved"):
        load_approved_image_records(metadata, tmp_path)


def test_image_split_is_reproducible_and_non_empty():
    records = [
        {
            "image": f"image-{index}.jpg",
            "caption": f"Image {index}",
            "source": "test",
            "license": "CC0",
        }
        for index in range(3)
    ]

    first = split_image_records(records, seed=12)
    second = split_image_records(records, seed=12)

    assert first == second
    assert all(first[name] for name in ("train", "validation", "test"))



def test_duplicate_image_content_and_caption_is_removed(tmp_path):
    (tmp_path / "first.jpg").write_bytes(b"same image bytes")
    (tmp_path / "second.jpg").write_bytes(b"same image bytes")
    metadata = tmp_path / "images.jsonl"
    records = [
        {
            "image": name,
            "caption": "A cat",
            "source": "author-created",
            "license": "CC0",
            "approved_for_training": True,
        }
        for name in ("first.jpg", "second.jpg")
    ]
    metadata.write_text(
        "".join(json.dumps(record) + "\\n" for record in records),
        encoding="utf-8",
    )

    loaded = load_approved_image_records(metadata, tmp_path)

    assert len(loaded) == 1
