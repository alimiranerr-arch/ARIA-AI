"""Evaluate an ARIA checkpoint on a held-out validation or test text split.

This reports next-byte language-model metrics only; it does not measure assistant,
programming, or Blender task competence.
"""

import argparse
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path

import torch

from aria.config import ARIAConfig
from aria.model import ARIAModel
from aria.tokenizer import ByteTokenizer


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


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
        raise ValueError("evaluation data must contain at least two tokens")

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
    parser.add_argument("--data", type=Path, default=Path("data/prepared/test.txt"))
    parser.add_argument(
        "--checkpoint", type=Path, default=Path("checkpoints/aria-small.pt")
    )
    parser.add_argument(
        "--split", choices=("validation", "test"), default="test",
        help="Label recorded in the evaluation report; use test only for final held-out evaluation",
    )
    parser.add_argument("--output-json", type=Path, default=None)
    args = parser.parse_args()

    if not args.data.is_file():
        raise SystemExit(f"Evaluation file not found: {args.data}")
    if not args.checkpoint.is_file():
        raise SystemExit(f"Checkpoint not found: {args.checkpoint}")

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    checkpoint = torch.load(args.checkpoint, map_location=device, weights_only=True)
    if not isinstance(checkpoint, dict) or not isinstance(checkpoint.get("config"), dict):
        raise SystemExit("Checkpoint is missing a valid model configuration")
    if "model_state_dict" not in checkpoint:
        raise SystemExit("Checkpoint does not contain model weights")

    config = ARIAConfig(**checkpoint["config"])
    model = ARIAModel(config).to(device)
    model.load_state_dict(checkpoint["model_state_dict"])

    text = args.data.read_text(encoding="utf-8")
    tokens = torch.tensor(ByteTokenizer().encode(text), dtype=torch.long)
    if tokens.numel() < 2:
        raise SystemExit("Evaluation text must contain at least two UTF-8 bytes")
    loss = evaluate_tokens(model, tokens, config.max_seq_len)
    # Perplexity can overflow for an untrained model; preserve loss and mark it unavailable.
    perplexity = math.exp(loss) if loss < 700 else None
    report = {
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "split": args.split,
        "data_path": str(args.data),
        "data_sha256": sha256_file(args.data),
        "checkpoint_path": str(args.checkpoint),
        "checkpoint_sha256": sha256_file(args.checkpoint),
        "checkpoint_step": checkpoint.get("step"),
        "model_config": config.__dict__,
        "device": str(device),
        "utf8_byte_count": int(tokens.numel()),
        "next_byte_loss": loss,
        "perplexity": perplexity,
        "metric_scope": "next-byte prediction on held-out text only",
        "assistant_quality_evaluated": False,
        "task_competence_evaluated": False,
    }
    print(f"{args.split.title()} next-byte loss: {loss:.4f}")
    print(f"Perplexity: {perplexity if perplexity is not None else 'overflow / unavailable'}")
    print("This does not measure chatbot, programming, or Blender competence.")
    if args.output_json is not None:
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output_json.with_name(args.output_json.name + ".tmp")
        try:
            temporary.write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + chr(10),
                encoding="utf-8",
            )
            temporary.replace(args.output_json)
        finally:
            if temporary.exists():
                temporary.unlink()
        print(f"Evaluation report: {args.output_json}")


if __name__ == "__main__":
    main()
