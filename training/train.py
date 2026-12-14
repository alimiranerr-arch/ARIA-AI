"""Train the ARIA prototype from random initialization on reviewed UTF-8 text."""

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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, help="Optional path override; must match the manifest train split.")
    parser.add_argument("--validation-data", type=Path, help="Optional path override; must match the manifest validation split.")
    parser.add_argument("--manifest", type=Path, default=Path("data/prepared/manifest.json"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--steps", type=int, default=500)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--seq-len", type=int, default=128)
    parser.add_argument("--learning-rate", type=float, default=3e-4)
    parser.add_argument("--eval-interval", type=int, default=50)
    parser.add_argument("--output", type=Path, default=Path("checkpoints/aria-small.pt"))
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

    if not args.data.is_file():
        raise SystemExit(
            f"Dataset not found: {args.data}. Add a legally usable UTF-8 text file first."
        )
    if args.steps <= 0 or args.batch_size <= 0 or args.eval_interval <= 0:
        raise SystemExit("steps, batch-size, and eval-interval must be positive")

    tokenizer = ByteTokenizer()
    encoded = tokenizer.encode(args.data.read_text(encoding="utf-8"))
    if args.seq_len <= 0:
        raise SystemExit("seq-len must be positive")
    if len(encoded) <= args.seq_len:
        raise SystemExit("Dataset is too small for the selected sequence length")
    tokens = torch.tensor(encoded, dtype=torch.long)

    validation_tokens = None
    if args.validation_data.is_file():
        validation_encoded = tokenizer.encode(
            args.validation_data.read_text(encoding="utf-8")
        )
        if len(validation_encoded) <= args.seq_len:
            raise SystemExit("Validation dataset is too small for the selected sequence length")
        validation_tokens = torch.tensor(validation_encoded, dtype=torch.long)
    else:
        print(f"Validation file not found ({args.validation_data}); validation is disabled.")

    torch.manual_seed(args.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    config = ARIAConfig(max_seq_len=args.seq_len)
    model = ARIAModel(config).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.learning_rate)

    best_validation_loss = float("inf")
    print(f"Device: {device}; parameters: {sum(p.numel() for p in model.parameters()):,}")
    model.train()
    for step in range(1, args.steps + 1):
        x, y = get_batch(tokens, args.batch_size, args.seq_len, device)
        _, loss = model(x, y)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()

        if step == 1 or step % args.eval_interval == 0 or step == args.steps:
            print(f"step {step}/{args.steps} - train loss: {loss.item():.4f}")
            if validation_tokens is not None:
                validation_loss = evaluate_tokens(
                    model, validation_tokens, seq_len=args.seq_len
                )
                print(f"step {step}/{args.steps} - validation loss: {validation_loss:.4f}")
                if validation_loss < best_validation_loss:
                    best_validation_loss = validation_loss
                    args.output.parent.mkdir(parents=True, exist_ok=True)
                    torch.save(
                        {
                            "config": config.__dict__,
                            "model_state_dict": model.state_dict(),
                            "tokenizer": "ByteTokenizer",
                            "seed": args.seed,
                            "dataset_manifest_sha256": provenance["manifest_sha256"],
                            "dataset_split_sha256": provenance["file_hashes"],
                            "step": step,
                            "validation_loss": validation_loss,
                        },
                        args.output,
                    )

    if validation_tokens is None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        torch.save(
            {
                "config": config.__dict__,
                "model_state_dict": model.state_dict(),
                "tokenizer": "ByteTokenizer",
                "seed": args.seed,
                "dataset_manifest_sha256": provenance["manifest_sha256"],
                "dataset_split_sha256": provenance["file_hashes"],
                "step": args.steps,
            },
            args.output,
        )
    print(f"Saved checkpoint: {args.output}")
    print("The test split remains untouched for final evaluation.")
    print("A short run validates the pipeline; it does not produce a capable assistant.")


if __name__ == "__main__":
    main()
