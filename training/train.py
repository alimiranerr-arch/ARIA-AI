"""Train or resume the ARIA prototype on reviewed UTF-8 text."""

import argparse
import hashlib
import json
from pathlib import Path

import torch

from aria.config import ARIAConfig
from aria.model import ARIAModel
from aria.tokenizer import ByteTokenizer
from training.evaluate import evaluate_tokens


def get_batch(tokens: torch.Tensor, batch_size: int, seq_len: int, device: torch.device):
    if len(tokens) <= seq_len:
        raise ValueError(f"Training text must contain more than {seq_len} UTF-8 bytes")
    starts = torch.randint(0, len(tokens) - seq_len - 1, (batch_size,))
    x = torch.stack([tokens[i : i + seq_len] for i in starts])
    y = torch.stack([tokens[i + 1 : i + seq_len + 1] for i in starts])
    return x.to(device), y.to(device)


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def save_checkpoint(
    path: Path,
    *,
    config: ARIAConfig,
    model: ARIAModel,
    optimizer: torch.optim.Optimizer,
    step: int,
    best_validation_loss: float,
    train_sha256: str,
    validation_sha256: str | None,
    seed: int,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    checkpoint = {
        "format_version": 2,
        "config": config.__dict__,
        "model_state_dict": model.state_dict(),
        "optimizer_state_dict": optimizer.state_dict(),
        "step": step,
        "best_validation_loss": best_validation_loss,
        "train_sha256": train_sha256,
        "validation_sha256": validation_sha256,
        "seed": seed,
        "cpu_rng_state": torch.get_rng_state(),
    }
    if torch.cuda.is_available():
        checkpoint["cuda_rng_states"] = torch.cuda.get_rng_state_all()
    temporary = path.with_name(path.name + ".tmp")
    try:
        torch.save(checkpoint, temporary)
        temporary.replace(path)
    finally:
        if temporary.exists():
            temporary.unlink()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/prepared/train.txt"))
    parser.add_argument("--validation-data", type=Path, default=Path("data/prepared/validation.txt"))
    parser.add_argument("--steps", type=int, default=500, help="Additional optimizer steps for this run")
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--seq-len", type=int, default=128)
    parser.add_argument("--learning-rate", type=float, default=3e-4)
    parser.add_argument("--eval-interval", type=int, default=50)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--resume", action="store_true", help="Continue from --output checkpoint")
    parser.add_argument("--media-manifest", type=Path, help="Require a matching rights-approved media dataset manifest")
    parser.add_argument("--output", type=Path, default=Path("checkpoints/aria-small.pt"))
    args = parser.parse_args()

    if not args.data.is_file():
        raise SystemExit(
            f"Dataset not found: {args.data}. Prepare a legally usable UTF-8 dataset first."
        )
    if args.steps <= 0 or args.batch_size <= 0 or args.eval_interval <= 0:
        raise SystemExit("steps, batch-size, and eval-interval must be positive")
    if args.seq_len <= 0 or args.learning_rate <= 0 or args.seed < 0:
        raise SystemExit("seq-len and learning-rate must be positive; seed cannot be negative")
    if args.resume and not args.output.is_file():
        raise SystemExit(f"Resume checkpoint not found: {args.output}")

    if args.media_manifest is not None:
        if not args.media_manifest.is_file():
            raise SystemExit(f"Media approval manifest not found: {args.media_manifest}")
        try:
            media_manifest = json.loads(args.media_manifest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SystemExit("Media approval manifest is invalid") from exc
        if (
            not isinstance(media_manifest, dict)
            or media_manifest.get("approved_records_only") is not True
            or media_manifest.get("source_grouped_split") is not True
            or media_manifest.get("training_started") is not False
            or media_manifest.get("model_weights_updated") is not False
            or media_manifest.get("train_sha256") != file_sha256(args.data)
            or media_manifest.get("validation_sha256") != (file_sha256(args.validation_data) if args.validation_data.is_file() else None)
        ):
            raise SystemExit("Media manifest approval or dataset hashes do not match; refusing media training")
        print("Media manifest verified: approved records and source-isolated split.")

    tokenizer = ByteTokenizer()
    encoded = tokenizer.encode(args.data.read_text(encoding="utf-8"))
    if len(encoded) <= args.seq_len + 1:
        raise SystemExit("Dataset is too small for the selected sequence length")
    tokens = torch.tensor(encoded, dtype=torch.long)
    train_sha256 = file_sha256(args.data)

    validation_tokens = None
    validation_sha256 = None
    if args.validation_data.is_file():
        validation_encoded = tokenizer.encode(
            args.validation_data.read_text(encoding="utf-8")
        )
        if len(validation_encoded) <= args.seq_len:
            raise SystemExit("Validation dataset is too small for the selected sequence length")
        validation_tokens = torch.tensor(validation_encoded, dtype=torch.long)
        validation_sha256 = file_sha256(args.validation_data)
    else:
        print(f"Validation file not found ({args.validation_data}); validation is disabled.")

    if not args.resume:
        torch.manual_seed(args.seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(args.seed)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    config = ARIAConfig(max_seq_len=args.seq_len)
    model = ARIAModel(config).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.learning_rate)
    start_step = 0
    best_validation_loss = float("inf")

    if args.resume:
        checkpoint = torch.load(args.output, map_location=device, weights_only=True)
        if checkpoint.get("format_version") != 2:
            raise SystemExit("Checkpoint format is not resumable; start a new run without --resume")
        if checkpoint.get("config") != config.__dict__:
            raise SystemExit("Checkpoint model configuration differs from the requested run")
        if checkpoint.get("train_sha256") != train_sha256:
            raise SystemExit("Training dataset changed; refusing to resume on different data")
        if checkpoint.get("validation_sha256") != validation_sha256:
            raise SystemExit("Validation dataset changed; refusing to resume with different validation data")
        model.load_state_dict(checkpoint["model_state_dict"])
        optimizer.load_state_dict(checkpoint["optimizer_state_dict"])
        start_step = int(checkpoint["step"])
        best_validation_loss = float(checkpoint.get("best_validation_loss", float("inf")))
        if "cpu_rng_state" in checkpoint:
            torch.set_rng_state(checkpoint["cpu_rng_state"].cpu())
        if device.type == "cuda" and "cuda_rng_states" in checkpoint:
            torch.cuda.set_rng_state_all(checkpoint["cuda_rng_states"])
        print(f"Resuming from optimizer step {start_step}.")

    target_step = start_step + args.steps
    print(f"Device: {device}; parameters: {sum(p.numel() for p in model.parameters()):,}")
    print(f"Training data SHA-256: {train_sha256}")
    model.train()
    for step in range(start_step + 1, target_step + 1):
        x, y = get_batch(tokens, args.batch_size, args.seq_len, device)
        _, loss = model(x, y)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()

        if step == start_step + 1 or step % args.eval_interval == 0 or step == target_step:
            print(f"step {step}/{target_step} - train loss: {loss.item():.4f}")
            if validation_tokens is not None:
                validation_loss = evaluate_tokens(
                    model, validation_tokens, seq_len=args.seq_len
                )
                print(f"step {step}/{target_step} - validation loss: {validation_loss:.4f}")
                if validation_loss < best_validation_loss:
                    best_validation_loss = validation_loss
                    save_checkpoint(
                        args.output, config=config, model=model, optimizer=optimizer,
                        step=step, best_validation_loss=best_validation_loss,
                        train_sha256=train_sha256, validation_sha256=validation_sha256,
                        seed=args.seed,
                    )
            else:
                save_checkpoint(
                    args.output, config=config, model=model, optimizer=optimizer,
                    step=step, best_validation_loss=best_validation_loss,
                    train_sha256=train_sha256, validation_sha256=validation_sha256,
                    seed=args.seed,
                )

    if validation_tokens is not None and not args.output.exists():
        save_checkpoint(
            args.output, config=config, model=model, optimizer=optimizer,
            step=target_step, best_validation_loss=best_validation_loss,
            train_sha256=train_sha256, validation_sha256=validation_sha256,
            seed=args.seed,
        )
    print(f"Checkpoint: {args.output}")
    print(f"Optimizer steps completed in this run: {args.steps}")
    print("The test split remains untouched for final evaluation.")
    print("This prototype learns next-byte patterns; it is not yet a capable assistant.")


if __name__ == "__main__":
    main()
