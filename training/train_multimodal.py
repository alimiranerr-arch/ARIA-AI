"""Train ARIA's small image-caption model on explicitly reviewed local data.

This trains ARIA's experimental weights from random initialization. It does not
upload images or captions. Only files under the supplied dataset root are read.
"""
from __future__ import annotations

import argparse
from datetime import date
import hashlib
import json
from io import BytesIO
import math
import random
from pathlib import Path
from urllib.parse import urlparse

import numpy as np
import torch
from torch.nn import functional as F

from aria.config import ARIAConfig
from aria.model import ARIAModel
from aria.multimodal import ARIAMultimodalModel
from aria.vision import ARIAVisionEncoder
from training.prepare_image_data import load_approved_image_records, split_image_records

BOS = 256
EOS = 257
PAD = 258
VOCAB_SIZE = 259
MAX_IMAGE_FILE_BYTES = 50_000_000
PROVENANCE_FIELDS = (
    "language", "source", "source_url", "dataset_version", "license",
    "license_url", "attribution", "training_permission_basis",
    "reviewed_by", "review_date",
)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _validate_review(record: dict, index: int) -> None:
    for field in PROVENANCE_FIELDS:
        value = record.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Image record {index}: {field} is required for training.")
    if record["language"] not in {"tr", "en", "mixed"}:
        raise ValueError(f"Image record {index}: language must be tr, en, or mixed.")
    for field in ("source_url", "license_url"):
        parsed = urlparse(record[field])
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError(f"Image record {index}: {field} must be HTTPS.")
    if record["dataset_version"].strip().lower() in {"main", "latest", "unknown", "n/a"}:
        raise ValueError(f"Image record {index}: dataset_version must be pinned.")
    try:
        review_date = date.fromisoformat(record["review_date"])
    except ValueError as exc:
        raise ValueError(f"Image record {index}: review_date must use YYYY-MM-DD.") from exc
    if review_date.isoformat() != record["review_date"]:
        raise ValueError(f"Image record {index}: review_date must use YYYY-MM-DD.")
    if record.get("decision") != "approved":
        raise ValueError(f"Image record {index}: decision must be approved.")
    if record.get("approved_for_training") is not True:
        raise ValueError(f"Image record {index}: approved_for_training must be true.")
    if record.get("upstream_sources_reviewed") is not True:
        raise ValueError(f"Image record {index}: upstream_sources_reviewed must be true.")


def _image_tensor(image_source: Path | bytes, image_size: int) -> torch.Tensor:
    try:
        from PIL import Image, ImageOps
    except ImportError as exc:
        raise RuntimeError("Install Pillow with: python -m pip install Pillow") from exc

    image_bytes = image_source.read_bytes() if isinstance(image_source, Path) else image_source
    with Image.open(BytesIO(image_bytes)) as source:
        if source.width * source.height > 50_000_000:
            raise ValueError("Image exceeds the 50-megapixel training limit.")
        image = ImageOps.exif_transpose(source).convert("RGB")
        image.thumbnail((image_size, image_size), Image.Resampling.LANCZOS)
        canvas = Image.new("RGB", (image_size, image_size), (127, 127, 127))
        x = (image_size - image.width) // 2
        y = (image_size - image.height) // 2
        canvas.paste(image, (x, y))
        pixels = np.asarray(canvas, dtype=np.float32) / 127.5 - 1.0
    return torch.from_numpy(pixels).permute(2, 0, 1).contiguous()


def _caption_bytes(caption: str, max_bytes: int) -> list[int]:
    encoded = caption.encode("utf-8")[:max_bytes]
    while encoded:
        try:
            encoded.decode("utf-8")
            break
        except UnicodeDecodeError:
            encoded = encoded[:-1]
    if not encoded:
        raise ValueError("Caption is empty after applying the byte limit.")
    return list(encoded)


def _make_batch(records, root: Path, image_size: int, max_caption_bytes: int, device):
    images = []
    inputs = []
    targets = []
    for record in records:
        path = (root / record["image"]).resolve(strict=True)
        if root not in path.parents:
            raise ValueError("Image path escapes the reviewed dataset root.")
        if path.stat().st_size > MAX_IMAGE_FILE_BYTES:
            raise ValueError("Image exceeds the 50 MB file limit.")
        image_bytes = path.read_bytes()
        actual_hash = hashlib.sha256(image_bytes).hexdigest()
        if actual_hash != record["image_sha256"]:
            raise ValueError(
                f"Image changed after approval/hash review: {record['image']}"
            )
        images.append(_image_tensor(image_bytes, image_size))
        caption = _caption_bytes(record["caption"], max_caption_bytes)
        inputs.append([BOS, *caption])
        targets.append([*caption, EOS])

    width = max(map(len, inputs))
    input_tensor = torch.full((len(records), width), PAD, dtype=torch.long)
    target_tensor = torch.full((len(records), width), PAD, dtype=torch.long)
    for row, (source, target) in enumerate(zip(inputs, targets)):
        input_tensor[row, :len(source)] = torch.tensor(source, dtype=torch.long)
        target_tensor[row, :len(target)] = torch.tensor(target, dtype=torch.long)
    return (
        torch.stack(images).to(device),
        input_tensor.to(device),
        target_tensor.to(device),
    )


@torch.no_grad()
def _evaluate(model, records, root, image_size, max_caption_bytes, device, batch_size, limit: int | None):
    was_training = model.training
    model.eval()
    total_loss = 0.0
    total_tokens = 0
    selected = records if limit is None else records[:limit]
    try:
        for start in range(0, len(selected), batch_size):
            batch = _make_batch(
                selected[start:start + batch_size], root, image_size, max_caption_bytes, device
            )
            images, inputs, targets = batch
            logits, _ = model(images, inputs)
            loss_sum = F.cross_entropy(
                logits.reshape(-1, VOCAB_SIZE),
                targets.reshape(-1),
                ignore_index=PAD,
                reduction="sum",
            )
            count = int((targets != PAD).sum().item())
            total_loss += float(loss_sum.item())
            total_tokens += count
    finally:
        model.train(was_training)
    if not total_tokens:
        raise ValueError("Evaluation split contains no caption tokens.")
    return total_loss / total_tokens


def _save_checkpoint(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    torch.save(payload, temporary)
    temporary.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metadata", type=Path, required=True, help="Human-reviewed local image-caption JSONL.")
    parser.add_argument("--dataset-root", type=Path, required=True, help="Folder containing the referenced images.")
    parser.add_argument("--output", type=Path, default=Path("checkpoints/aria-vision-small.pt"))
    parser.add_argument("--last-checkpoint", type=Path, default=Path("checkpoints/aria-vision-last.pt"))
    parser.add_argument("--resume", action="store_true", help="Resume from --last-checkpoint.")
    parser.add_argument("--steps", type=int, default=500, help="Total target optimizer steps.")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--eval-interval", type=int, default=50)
    parser.add_argument(
        "--eval-limit", type=int, default=512,
        help="Records evaluated in each validation/test split; use 0 to evaluate all.",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--image-size", type=int, default=128)
    parser.add_argument("--patch-size", type=int, default=16)
    parser.add_argument("--max-seq-len", type=int, default=256)
    parser.add_argument("--max-caption-bytes", type=int, default=160)
    parser.add_argument("--learning-rate", type=float, default=3e-4)
    args = parser.parse_args()

    if args.steps < 1 or args.batch_size < 1 or args.eval_interval < 1:
        parser.error("steps, batch-size, and eval-interval must be positive.")
    if args.eval_limit < 0:
        parser.error("eval-limit must be zero (all records) or a positive number.")
    if args.output.resolve() == args.last_checkpoint.resolve():
        parser.error("--output and --last-checkpoint must be different files.")
    if args.patch_size < 1 or args.image_size < args.patch_size or args.image_size % args.patch_size:
        parser.error("image-size and patch-size must be positive, and image-size divisible by patch-size.")
    if args.image_size > 512:
        parser.error("image-size is capped at 512 for this small research model.")
    if not math.isfinite(args.learning_rate) or args.learning_rate <= 0:
        parser.error("learning-rate must be a finite positive number.")
    image_tokens = (args.image_size // args.patch_size) ** 2
    if args.max_seq_len <= image_tokens + 1 or args.max_caption_bytes < 1:
        parser.error("max-seq-len leaves no room for caption tokens.")
    args.max_caption_bytes = min(
        args.max_caption_bytes, args.max_seq_len - image_tokens - 1
    )
    root = args.dataset_root.resolve(strict=True)
    metadata = args.metadata.resolve(strict=True)

    try:
        metadata_sha256 = _sha256_file(metadata)
        records = load_approved_image_records(metadata, root)
        for index, record in enumerate(records, 1):
            _validate_review(record, index)
        if _sha256_file(metadata) != metadata_sha256:
            raise ValueError("Image metadata changed while it was being read.")
    except (OSError, ValueError) as exc:
        parser.error(f"Refusing unreviewed or invalid image data: {exc}")

    splits = split_image_records(records, seed=args.seed)
    if not splits["train"] or not splits["validation"] or not splits["test"]:
        parser.error("At least one image group is required in each data split.")

    torch.manual_seed(args.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    config = ARIAConfig(
        vocab_size=VOCAB_SIZE,
        max_seq_len=args.max_seq_len,
        d_model=128,
        n_heads=4,
        n_layers=2,
        dropout=0.1,
    )
    language_model = ARIAModel(config)
    vision_encoder = ARIAVisionEncoder(
        patch_size=args.patch_size,
        vision_width=128,
        output_width=config.d_model,
    )
    model = ARIAMultimodalModel(language_model, vision_encoder).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.learning_rate)
    sampler = random.Random(args.seed)
    best_validation = float("inf")

    provenance = {
        "metadata_sha256": metadata_sha256,
        "dataset_root_name": root.name,
        "seed": args.seed,
        "splits": {
            name: [
                {
                    "image_sha256": record["image_sha256"],
                    "caption_sha256": hashlib.sha256(
                        record["caption"].encode("utf-8")
                    ).hexdigest(),
                    **{field: record[field] for field in PROVENANCE_FIELDS},
                }
                for record in split
            ]
            for name, split in splits.items()
        },
    }
    manifest_raw = json.dumps(
        provenance, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    manifest_sha256 = hashlib.sha256(manifest_raw).hexdigest()
    training_config = {
        "seed": args.seed,
        "batch_size": args.batch_size,
        "eval_interval": args.eval_interval,
        "eval_limit": args.eval_limit,
        "image_size": args.image_size,
        "patch_size": args.patch_size,
        "max_seq_len": args.max_seq_len,
        "max_caption_bytes": args.max_caption_bytes,
        "learning_rate": args.learning_rate,
        "device": device.type,
        "cuda_device_count": torch.cuda.device_count() if device.type == "cuda" else 0,
    }

    start_step = 0
    if args.resume:
        if not args.last_checkpoint.is_file():
            parser.error(f"Resume checkpoint not found: {args.last_checkpoint}")
        try:
            resumed = torch.load(args.last_checkpoint, map_location=device, weights_only=True)
        except (OSError, RuntimeError, ValueError) as exc:
            parser.error(f"Cannot load resume checkpoint: {exc}")
        if resumed.get("model_type") != "aria_multimodal_image_caption":
            parser.error("Resume checkpoint is not an ARIA image-caption checkpoint.")
        if resumed.get("training_manifest_sha256") != manifest_sha256:
            parser.error("Resume requires the exact same approved image dataset manifest.")
        if resumed.get("training_config") != training_config:
            parser.error("Resume requires the same seed, model, and training settings.")
        try:
            model.load_state_dict(resumed["model_state_dict"])
            optimizer.load_state_dict(resumed["optimizer_state_dict"])
            start_step = int(resumed["step"])
            sampler.setstate(resumed["sampler_rng_state"])
            torch.set_rng_state(resumed["torch_rng_state"].cpu())
            if device.type == "cuda":
                cuda_states = resumed["cuda_rng_states"]
                if len(cuda_states) != torch.cuda.device_count():
                    parser.error("Resume requires the same number of CUDA devices.")
                torch.cuda.set_rng_state_all(cuda_states)
            previous_best = resumed.get("best_validation_loss")
            best_validation = float(previous_best) if previous_best is not None else float("inf")
        except (KeyError, TypeError, ValueError, RuntimeError) as exc:
            parser.error(f"Resume checkpoint is incomplete or incompatible: {exc}")
        if start_step >= args.steps:
            parser.error("--steps is a total target; choose a value greater than the saved step.")
        print(f"Resuming at optimizer step {start_step}")

    def checkpoint_payload(step: int, validation_loss: float | None) -> dict:
        return {
            "model_type": "aria_multimodal_image_caption",
            "config": config.__dict__,
            "image_size": args.image_size,
            "patch_size": args.patch_size,
            "vision_width": 128,
            "special_tokens": {"bos": BOS, "eos": EOS, "pad": PAD},
            "model_state_dict": model.state_dict(),
            "optimizer_state_dict": optimizer.state_dict(),
            "torch_rng_state": torch.get_rng_state(),
            "cuda_rng_states": torch.cuda.get_rng_state_all() if device.type == "cuda" else [],
            "sampler_rng_state": sampler.getstate(),
            "best_validation_loss": validation_loss,
            "validation_record_count": (
                len(splits["validation"]) if args.eval_limit == 0 else min(len(splits["validation"]), args.eval_limit)
            ),
            "training_manifest_sha256": manifest_sha256,
            "training_manifest": provenance,
            "training_config": training_config,
            "step": step,
        }

    if not args.resume:
        _save_checkpoint(args.last_checkpoint, checkpoint_payload(0, None))

    for step in range(start_step + 1, args.steps + 1):
        model.train()
        batch_records = [
            splits["train"][sampler.randrange(len(splits["train"]))]
            for _ in range(args.batch_size)
        ]
        images, inputs, targets = _make_batch(
            batch_records, root, args.image_size, args.max_caption_bytes, device
        )
        optimizer.zero_grad(set_to_none=True)
        logits, _ = model(images, inputs)
        loss = F.cross_entropy(
            logits.reshape(-1, VOCAB_SIZE), targets.reshape(-1), ignore_index=PAD
        )
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()

        if step % args.eval_interval == 0 or step == args.steps:
            validation_loss = _evaluate(
                model, splits["validation"], root, args.image_size,
                args.max_caption_bytes, device, args.batch_size,
                None if args.eval_limit == 0 else args.eval_limit,
            )
            print(f"step {step}/{args.steps} train_loss={loss.item():.4f} validation_loss={validation_loss:.4f} validation_records={min(len(splits['validation']), args.eval_limit) if args.eval_limit else len(splits['validation'])}")
            if validation_loss < best_validation:
                best_validation = validation_loss
                _save_checkpoint(args.output, checkpoint_payload(step, best_validation))
            _save_checkpoint(args.last_checkpoint, checkpoint_payload(step, best_validation))

    checkpoint = torch.load(args.output, map_location=device, weights_only=True)
    model.load_state_dict(checkpoint["model_state_dict"])
    test_loss = _evaluate(
        model, splits["test"], root, args.image_size,
        args.max_caption_bytes, device, args.batch_size,
        None if args.eval_limit == 0 else args.eval_limit,
    )
    checkpoint["held_out_test_loss"] = test_loss
    checkpoint["held_out_test_record_count"] = (
        len(splits["test"]) if args.eval_limit == 0 else min(len(splits["test"]), args.eval_limit)
    )
    _save_checkpoint(args.output, checkpoint)
    print(f"Best validation loss: {best_validation:.4f}")
    print(f"Held-out test loss: {test_loss:.4f}")
    print(f"Test records evaluated: {checkpoint['held_out_test_record_count']}/{len(splits['test'])}")
    print("These next-byte metrics do not establish image understanding or chatbot quality.")


if __name__ == "__main__":
    main()
