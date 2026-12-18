"""Train ARIA's unconditional image diffusion baseline on reviewed local images.

Example:
python -m training.train_image_diffusion --metadata data/image_splits/train.jsonl \
  --dataset-root ./my_local_images --output-dir ./runs/aria-image-v1
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

import torch
from torch.utils.data import DataLoader

from aria.media.diffusion import ARIADiffusionProcess, ARIAImageDenoiser
from training.image_dataset import ARIALocalImageDataset


def _save_checkpoint(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    torch.save(payload, temporary)
    temporary.replace(path)


def train(args: argparse.Namespace) -> Path:
    if args.epochs < 1 or args.batch_size < 1 or args.learning_rate <= 0:
        raise ValueError("epochs, batch_size, and learning_rate must be positive")
    if args.checkpoint_every < 1:
        raise ValueError("checkpoint_every must be positive")

    random.seed(args.seed)
    torch.manual_seed(args.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(args.seed)

    device = torch.device(args.device)
    dataset = ARIALocalImageDataset(
        args.metadata, args.dataset_root, image_size=args.image_size
    )
    model = ARIAImageDenoiser(base_channels=args.base_channels).to(device)
    diffusion = ARIADiffusionProcess(timesteps=args.timesteps).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.learning_rate)
    manifest_hash = hashlib.sha256(Path(args.metadata).read_bytes()).hexdigest()
    start_epoch = 0
    global_step = 0

    if args.resume:
        checkpoint = torch.load(args.resume, map_location=device, weights_only=False)
        if checkpoint.get("manifest_sha256") != manifest_hash:
            raise ValueError("resume checkpoint was created from a different metadata file")
        model.load_state_dict(checkpoint["model"])
        diffusion.load_state_dict(checkpoint["diffusion"])
        optimizer.load_state_dict(checkpoint["optimizer"])
        start_epoch = int(checkpoint["epoch"]) + 1
        global_step = int(checkpoint["global_step"])
        torch.set_rng_state(checkpoint["torch_rng_state"].cpu())
        random.setstate(checkpoint["python_rng_state"])
        if torch.cuda.is_available() and checkpoint.get("cuda_rng_state") is not None:
            torch.cuda.set_rng_state_all(checkpoint["cuda_rng_state"])

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    latest = output_dir / "latest.pt"

    for epoch in range(start_epoch, args.epochs):
        loader_generator = torch.Generator().manual_seed(args.seed + epoch)
        loader = DataLoader(
            dataset,
            batch_size=args.batch_size,
            shuffle=True,
            num_workers=args.workers,
            generator=loader_generator,
            pin_memory=device.type == "cuda",
        )
        model.train()
        running_loss = 0.0
        for batch in loader:
            images = batch.to(device, non_blocking=True)
            optimizer.zero_grad(set_to_none=True)
            loss = diffusion.training_loss(model, images)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()
            running_loss += float(loss.detach().cpu())
            global_step += 1

        average_loss = running_loss / max(len(loader), 1)
        payload = {
            "format_version": 1,
            "epoch": epoch,
            "global_step": global_step,
            "average_training_loss": average_loss,
            "model": model.state_dict(),
            "diffusion": diffusion.state_dict(),
            "optimizer": optimizer.state_dict(),
            "model_config": {
                "image_channels": 3,
                "base_channels": args.base_channels,
                "time_embedding_width": 128,
                "image_size": args.image_size,
            },
            "diffusion_config": {"timesteps": args.timesteps},
            "training_config": vars(args),
            "manifest_sha256": manifest_hash,
            "torch_rng_state": torch.get_rng_state(),
            "python_rng_state": random.getstate(),
            "cuda_rng_state": torch.cuda.get_rng_state_all() if torch.cuda.is_available() else None,
            "note": "Unconditional model: captions are provenance only, not text conditioning.",
        }
        _save_checkpoint(latest, payload)
        if (epoch + 1) % args.checkpoint_every == 0:
            _save_checkpoint(output_dir / f"epoch-{epoch + 1:04d}.pt", payload)
        print(
            f"epoch {epoch + 1}/{args.epochs} "
            f"steps={global_step} loss={average_loss:.6f}"
        )

    return latest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metadata", type=Path, required=True)
    parser.add_argument("--dataset-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("runs/aria-image"))
    parser.add_argument("--image-size", type=int, default=64)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--epochs", type=int, default=1)
    parser.add_argument("--learning-rate", type=float, default=2e-4)
    parser.add_argument("--timesteps", type=int, default=100)
    parser.add_argument("--base-channels", type=int, default=32)
    parser.add_argument("--workers", type=int, default=0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--checkpoint-every", type=int, default=1)
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    parser.add_argument("--resume", type=Path)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    checkpoint = train(args)
    print(f"checkpoint saved: {checkpoint}")
    print("Reminder: this baseline is unconditional; captions do not control image content.")


if __name__ == "__main__":
    main()
