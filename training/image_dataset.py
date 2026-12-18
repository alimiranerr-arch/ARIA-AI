"""Local-only image dataset for ARIA's diffusion research model."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageOps
from torch.utils.data import Dataset


class ARIALocalImageDataset(Dataset):
    """Load reviewed JSONL image records from a local folder.

    Captions and provenance are retained in the manifest for auditability;
    this unconditional model does not consume captions as conditioning.
    """

    def __init__(
        self,
        metadata_path: str | Path,
        dataset_root: str | Path,
        image_size: int = 64,
        verify_hashes: bool = True,
    ) -> None:
        self.metadata_path = Path(metadata_path)
        self.root = Path(dataset_root).resolve()
        if image_size < 8:
            raise ValueError("image_size must be at least 8")
        if not self.metadata_path.is_file():
            raise FileNotFoundError(f"metadata file not found: {self.metadata_path}")
        self.image_size = image_size
        self.records: list[dict[str, str]] = []

        for line_number, line in enumerate(
            self.metadata_path.read_text(encoding="utf-8").splitlines(), 1
        ):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid JSON on line {line_number}") from exc
            relative = Path(record.get("image", ""))
            if relative.is_absolute():
                raise ValueError(f"line {line_number}: image path must be relative")
            image_path = (self.root / relative).resolve()
            if self.root not in image_path.parents:
                raise ValueError(f"line {line_number}: image path escapes dataset folder")
            if image_path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
                raise ValueError(f"line {line_number}: unsupported image format")
            if not image_path.is_file():
                raise FileNotFoundError(f"line {line_number}: image not found: {relative}")
            if verify_hashes and record.get("image_sha256"):
                digest = hashlib.sha256(image_path.read_bytes()).hexdigest()
                if digest != record["image_sha256"]:
                    raise ValueError(f"line {line_number}: image hash mismatch")
            self.records.append({**record, "image": relative.as_posix()})

        if not self.records:
            raise ValueError("metadata contains no image records")

    def __len__(self) -> int:
        return len(self.records)

    def __getitem__(self, index: int) -> torch.Tensor:
        record = self.records[index]
        path = (self.root / record["image"]).resolve()
        with Image.open(path) as source:
            image = ImageOps.fit(
                source.convert("RGB"),
                (self.image_size, self.image_size),
                method=Image.Resampling.LANCZOS,
                centering=(0.5, 0.5),
            )
            pixels = np.asarray(image, dtype=np.uint8).copy()
        tensor = torch.from_numpy(pixels).permute(2, 0, 1).float() / 127.5 - 1.0
        return tensor
