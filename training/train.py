"""Train the ARIA prototype from random initialization on a UTF-8 text file."""

import argparse
from pathlib import Path

import torch

from aria.config import ARIAConfig
from aria.model import ARIAModel
from aria.tokenizer import ByteTokenizer


def get_batch(tokens: torch.Tensor, batch_size: int, seq_len: int, device: torch.device):
    if len(tokens) <= seq_len:
        raise ValueError(f"Training text must contain more than {seq_len} UTF-8 bytes")
    starts = torch.randint(0, len(tokens) - seq_len - 1, (batch_size,))
    x = torch.stack([tokens[i : i + seq_len] for i in starts])
    y = torch.stack([tokens[i + 1 : i + seq_len + 1] for i in starts])
    return x.to(device), y.to(device)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/train.txt"))
    parser.add_argument("--steps", type=int, default=500)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--seq-len", type=int, default=128)
    parser.add_argument("--learning-rate", type=float, default=3e-4)
    parser.add_argument("--output", type=Path, default=Path("checkpoints/aria-small.pt"))
    args = parser.parse_args()

    if not args.data.is_file():
        raise SystemExit(
            f"Dataset not found: {args.data}. Add a legally usable UTF-8 text file first."
        )
    if args.steps <= 0 or args.batch_size <= 0:
        raise SystemExit("steps and batch-size must be positive")

    tokenizer = ByteTokenizer()
    encoded = tokenizer.encode(args.data.read_text(encoding="utf-8"))
    if len(encoded) <= args.seq_len + 1:
        raise SystemExit("Dataset is too small for the selected sequence length")
    tokens = torch.tensor(encoded, dtype=torch.long)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    config = ARIAConfig(max_seq_len=args.seq_len)
    model = ARIAModel(config).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.learning_rate)

    print(f"Device: {device}; parameters: {sum(p.numel() for p in model.parameters()):,}")
    model.train()
    for step in range(1, args.steps + 1):
        x, y = get_batch(tokens, args.batch_size, args.seq_len, device)
        _, loss = model(x, y)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        if step == 1 or step % 50 == 0:
            print(f"step {step}/{args.steps} - loss: {loss.item():.4f}")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"config": config.__dict__, "model_state_dict": model.state_dict()}, args.output)
    print(f"Saved checkpoint: {args.output}")
    print("Note: a short run validates the pipeline; it does not produce a capable assistant.")


if __name__ == "__main__":
    main()
