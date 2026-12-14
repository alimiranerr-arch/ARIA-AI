"""Train the ARIA prototype from random initialization on manifest-reviewed UTF-8 text."""
from __future__ import annotations

import argparse
from pathlib import Path

import torch

from aria.config import ARIAConfig
from aria.model import ARIAModel
from aria.tokenizer import ByteTokenizer
from training.evaluate import evaluate_tokens
from training.verified_dataset import verify_prepared_dataset


def get_batch(tokens: torch.Tensor, batch_size: int, seq_len: int, device: torch.device):
    if len(tokens) <= seq_len:
        raise ValueError(f"Training text must contain more than {seq_len} UTF-8 bytes")
    starts = torch.randint(0, len(tokens) - seq_len, (batch_size,))
    x = torch.stack([tokens[i : i + seq_len] for i in starts])
    y = torch.stack([tokens[i + 1 : i + seq_len + 1] for i in starts])
    return x.to(device), y.to(device)


def save_checkpoint(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_name(path.name + ".tmp")
    torch.save(payload, temporary_path)
    temporary_path.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, help="Optional path override; must match the manifest train split.")
    parser.add_argument("--validation-data", type=Path, help="Optional path override; must match the manifest validation split.")
    parser.add_argument("--manifest", type=Path, default=Path("data/prepared/manifest.json"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--steps", type=int, default=500, help="Total target optimizer steps, including resumed steps.")
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--seq-len", type=int, default=128)
    parser.add_argument("--learning-rate", type=float, default=3e-4)
    parser.add_argument("--eval-interval", type=int, default=50)
    parser.add_argument("--output", type=Path, default=Path("checkpoints/aria-small.pt"), help="Best validation-loss checkpoint for evaluation/generation.")
    parser.add_argument("--last-checkpoint", type=Path, default=Path("checkpoints/aria-last.pt"), help="Latest resumable checkpoint.")
    parser.add_argument("--resume", action="store_true", help="Continue from --last-checkpoint.")
    args = parser.parse_args()

    try:
        provenance = verify_prepared_dataset(args.manifest)
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Training requires a valid prepared dataset manifest: {exc}") from exc

    expected_data = provenance["files"]["train"]
    expected_validation = provenance["files"]["validation"]
    if args.data is not None and args.data.resolve() != expected_data:
        raise SystemExit("--data must be the train.txt recorded beside the manifest")
    if args.validation_data is not None and args.validation_data.resolve() != expected_validation:
        raise SystemExit("--validation-data must match the manifest validation.txt")
    args.data = expected_data
    args.validation_data = expected_validation

    if not args.data.is_file() or not args.validation_data.is_file():
        raise SystemExit("The verified train and validation split files are required.")
    if args.steps <= 0 or args.batch_size <= 0 or args.eval_interval <= 0 or args.seq_len <= 0:
        raise SystemExit("steps, batch-size, eval-interval, and seq-len must be positive")
    if args.learning_rate <= 0:
        raise SystemExit("learning-rate must be positive")
    if args.output.resolve() == args.last_checkpoint.resolve():
        raise SystemExit("--output and --last-checkpoint must be different files")

    tokenizer = ByteTokenizer()
    encoded = tokenizer.encode(args.data.read_text(encoding="utf-8"))
    validation_encoded = tokenizer.encode(args.validation_data.read_text(encoding="utf-8"))
    if len(encoded) <= args.seq_len:
        raise SystemExit("Training dataset is too small for the selected sequence length")
    if len(validation_encoded) <= args.seq_len:
        raise SystemExit("Validation dataset is too small for the selected sequence length")
    tokens = torch.tensor(encoded, dtype=torch.long)
    validation_tokens = torch.tensor(validation_encoded, dtype=torch.long)

    torch.manual_seed(args.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    config = ARIAConfig(max_seq_len=args.seq_len)
    model = ARIAModel(config).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.learning_rate)

    training_config = {
        "seed": args.seed,
        "batch_size": args.batch_size,
        "seq_len": args.seq_len,
        "learning_rate": args.learning_rate,
    }
    start_step = 1
    best_validation_loss = float("inf")
    if args.resume:
        if not args.last_checkpoint.is_file():
            raise SystemExit(f"Resume checkpoint not found: {args.last_checkpoint}")
        try:
            checkpoint = torch.load(
                args.last_checkpoint, map_location=device, weights_only=True
            )
        except (OSError, RuntimeError, ValueError) as exc:
            raise SystemExit(f"Could not safely load resume checkpoint: {exc}") from exc
        if not isinstance(checkpoint, dict) or checkpoint.get("checkpoint_schema_version") != 2:
            raise SystemExit("Resume checkpoint is missing supported optimizer/provenance state.")
        if checkpoint.get("dataset_manifest_sha256") != provenance["manifest_sha256"]:
            raise SystemExit("Resume checkpoint belongs to a different prepared dataset.")
        if checkpoint.get("dataset_split_sha256") != provenance["file_hashes"]:
            raise SystemExit("Resume checkpoint split hashes do not match.")
        if checkpoint.get("config") != config.__dict__:
            raise SystemExit("Resume checkpoint model configuration does not match.")
        if checkpoint.get("training_config") != training_config:
            raise SystemExit("Seed, batch size, sequence length, and learning rate must match when resuming.")
        if not isinstance(checkpoint.get("optimizer_state_dict"), dict):
            raise SystemExit("Resume checkpoint has no optimizer state.")
        try:
            model.load_state_dict(checkpoint["model_state_dict"], strict=True)
            optimizer.load_state_dict(checkpoint["optimizer_state_dict"])
        except (KeyError, RuntimeError, ValueError) as exc:
            raise SystemExit(f"Resume checkpoint state is invalid: {exc}") from exc
        saved_step = checkpoint.get("step")
        saved_best = checkpoint.get("best_validation_loss")
        cpu_rng_state = checkpoint.get("torch_rng_state")
        if isinstance(saved_step, bool) or not isinstance(saved_step, int) or saved_step < 1:
            raise SystemExit("Resume checkpoint has an invalid step.")
        if not isinstance(saved_best, (int, float)) or not torch.isfinite(torch.tensor(saved_best)):
            raise SystemExit("Resume checkpoint has an invalid best validation loss.")
        if not isinstance(cpu_rng_state, torch.Tensor):
            raise SystemExit("Resume checkpoint has no CPU random-generator state.")
        if args.steps <= saved_step:
            raise SystemExit(f"--steps must exceed the saved step ({saved_step}).")
        best_validation_loss = float(saved_best)
        start_step = saved_step + 1
        torch.set_rng_state(cpu_rng_state.cpu())
        cuda_rng_states = checkpoint.get("cuda_rng_states", [])
        if device.type == "cuda":
            if not isinstance(cuda_rng_states, list) or len(cuda_rng_states) != torch.cuda.device_count():
                raise SystemExit("CUDA device count does not match the resume checkpoint.")
            torch.cuda.set_rng_state_all(cuda_rng_states)
        print(f"Resuming at step {start_step} from {args.last_checkpoint}")

    print(f"Device: {device}; parameters: {sum(p.numel() for p in model.parameters()):,}")
    for step in range(start_step, args.steps + 1):
        model.train()
        x, y = get_batch(tokens, args.batch_size, args.seq_len, device)
        _, loss = model(x, y)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()

        if step == 1 or step % args.eval_interval == 0 or step == args.steps:
            validation_loss = evaluate_tokens(
                model, validation_tokens, seq_len=args.seq_len
            )
            print(
                f"step {step}/{args.steps} - train loss: {loss.item():.4f} "
                f"- validation loss: {validation_loss:.4f}"
            )
            payload = {
                "checkpoint_schema_version": 2,
                "config": config.__dict__,
                "model_state_dict": model.state_dict(),
                "optimizer_state_dict": optimizer.state_dict(),
                "tokenizer": "ByteTokenizer",
                "seed": args.seed,
                "training_config": training_config,
                "dataset_manifest_sha256": provenance["manifest_sha256"],
                "dataset_split_sha256": provenance["file_hashes"],
                "torch_rng_state": torch.get_rng_state(),
                "cuda_rng_states": torch.cuda.get_rng_state_all() if device.type == "cuda" else [],
                "step": step,
                "best_validation_loss": min(best_validation_loss, validation_loss),
                "validation_loss": validation_loss,
            }
            save_checkpoint(args.last_checkpoint, payload)
            if validation_loss < best_validation_loss:
                best_validation_loss = validation_loss
                payload["best_validation_loss"] = best_validation_loss
                save_checkpoint(args.output, payload)

    if not args.output.is_file():
        raise SystemExit("No best checkpoint was saved; inspect the validation split.")
    print(f"Saved best checkpoint: {args.output}")
    print(f"Saved resumable latest checkpoint: {args.last_checkpoint}")
    print("The test split remains untouched for final evaluation.")
    print("A short run validates the pipeline; it does not produce a capable assistant.")


if __name__ == "__main__":
    main()
