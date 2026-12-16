"""Evaluate a trained ARIA checkpoint on held-out UTF-8 text."""

import argparse
from pathlib import Path

import torch

from aria.config import ARIAConfig
from aria.model import ARIAModel
from aria.tokenizer import ByteTokenizer
from training.verified_dataset import verify_prepared_dataset


@torch.no_grad()
def evaluate_tokens(
    model: ARIAModel, tokens: torch.Tensor, seq_len: int
) -> float:
    """Return token-weighted next-byte loss without updating model weights."""
    if tokens.ndim != 1:
        raise ValueError("tokens must be a one-dimensional tensor")
    if seq_len <= 0:
        raise ValueError("seq_len must be positive")
    if tokens.numel() < 2:
        raise ValueError("validation data must contain at least two tokens")

    was_training = model.training
    model.eval()
    total_loss = 0.0
    total_tokens = 0
    try:
        for start in range(0, tokens.numel() - 1, seq_len):
            segment = tokens[start : start + seq_len + 1]
            if segment.numel() < 2:
                continue
            inputs = segment[:-1].unsqueeze(0).to(next(model.parameters()).device)
            targets = segment[1:].unsqueeze(0).to(inputs.device)
            _, loss = model(inputs, targets)
            count = targets.numel()
            total_loss += float(loss.item()) * count
            total_tokens += count
    finally:
        model.train(was_training)

    return total_loss / total_tokens


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=Path("data/prepared/manifest.json"))
    parser.add_argument("--split", choices=("validation", "test"), default="test")
    parser.add_argument("--data", type=Path, help="Optional path override; must match the selected manifest split.")
    parser.add_argument(
        "--checkpoint", type=Path, default=Path("checkpoints/aria-small.pt")
    )
    args = parser.parse_args()

    try:
        provenance = verify_prepared_dataset(args.manifest)
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Evaluation requires a valid prepared dataset manifest: {exc}") from exc
    data_path = provenance["files"][args.split]
    if args.data is not None and args.data.resolve() != data_path:
        raise SystemExit(f"--data must match the manifest {args.split} split")
    if not args.checkpoint.is_file():
        raise SystemExit(f"Checkpoint not found: {args.checkpoint}")

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    checkpoint = torch.load(args.checkpoint, map_location=device, weights_only=True)
    if checkpoint.get("tokenizer") != "ByteTokenizer":
        raise SystemExit("Checkpoint tokenizer metadata is missing or unsupported.")
    if checkpoint.get("dataset_manifest_sha256") != provenance["manifest_sha256"]:
        raise SystemExit("Checkpoint and evaluation dataset manifests do not match.")
    config = ARIAConfig(**checkpoint["config"])
    model = ARIAModel(config).to(device)
    model.load_state_dict(checkpoint["model_state_dict"])

    text = data_path.read_text(encoding="utf-8")
    tokens = torch.tensor(ByteTokenizer().encode(text), dtype=torch.long)
    loss = evaluate_tokens(model, tokens, config.max_seq_len)
    print(f"{args.split.title()} next-byte loss: {loss:.4f}")
    print("This metric measures prediction on held-out text, not chatbot quality.")


if __name__ == "__main__":
    main()
