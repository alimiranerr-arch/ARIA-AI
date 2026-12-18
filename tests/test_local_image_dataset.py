import hashlib
import json

import pytest
import torch
from PIL import Image

from training.image_dataset import ARIALocalImageDataset


def write_record(tmp_path, name="sample.png"):
    image_path = tmp_path / name
    Image.new("RGB", (13, 9), (120, 80, 40)).save(image_path)
    digest = hashlib.sha256(image_path.read_bytes()).hexdigest()
    metadata = tmp_path / "train.jsonl"
    metadata.write_text(
        json.dumps({
            "image": name,
            "caption": "test image",
            "source": "test fixture",
            "license": "test-only",
            "image_sha256": digest,
        }) + "\n",
        encoding="utf-8",
    )
    return metadata


def test_local_dataset_returns_normalized_rgb_tensor(tmp_path):
    metadata = write_record(tmp_path)
    dataset = ARIALocalImageDataset(metadata, tmp_path, image_size=16)
    image = dataset[0]
    assert image.shape == (3, 16, 16)
    assert image.dtype == torch.float32
    assert image.min() >= -1
    assert image.max() <= 1


def test_local_dataset_detects_changed_image(tmp_path):
    metadata = write_record(tmp_path)
    (tmp_path / "sample.png").write_bytes(b"changed")
    with pytest.raises(ValueError, match="hash mismatch"):
        ARIALocalImageDataset(metadata, tmp_path)


def test_local_dataset_rejects_path_escape(tmp_path):
    metadata = tmp_path / "train.jsonl"
    metadata.write_text(
        json.dumps({"image": "../outside.png"}) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="escapes"):
        ARIALocalImageDataset(metadata, tmp_path)


def test_local_dataset_rejects_empty_manifest(tmp_path):
    metadata = tmp_path / "empty.jsonl"
    metadata.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="no image records"):
        ARIALocalImageDataset(metadata, tmp_path)
