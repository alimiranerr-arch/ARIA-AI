"""Generate raw text continuations from a verified ARIA checkpoint.

This byte-level research model is not instruction-tuned and is not a reliable
chat assistant. It runs locally and does not save prompts or generated text.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import torch

from aria.config import ARIAConfig
from aria.generation import generate
from aria.model import ARIAModel
from aria.tokenizer import ByteTokenizer


def load_model(checkpoint_path: Path, device: torch.device) -> ARIAModel:
    if not checkpoint_path.is_file():
        raise ValueError(
            f"Checkpoint not found: {checkpoint_path}. Prepare approved data and train ARIA first."
        )
    try:
        checkpoint = torch.load(
            checkpoint_path, map_location=device, weights_only=True
        )
    except (OSError, RuntimeError, ValueError) as exc:
        raise ValueError(f"Could not safely read the checkpoint: {exc}") from exc
    if not isinstance(checkpoint, dict):
        raise ValueError("Checkpoint must contain a metadata dictionary.")
    if checkpoint.get("tokenizer") != "ByteTokenizer":
        raise ValueError("Checkpoint tokenizer is missing or unsupported.")
    if not isinstance(checkpoint.get("dataset_manifest_sha256"), str):
        raise ValueError("Checkpoint has no reviewed dataset provenance.")
    split_hashes = checkpoint.get("dataset_split_sha256")
    if not isinstance(split_hashes, dict) or not all(
        isinstance(split_hashes.get(name), str)
        for name in ("train", "validation", "test")
    ):
        raise ValueError("Checkpoint dataset split provenance is incomplete.")
    config_data = checkpoint.get("config")
    state = checkpoint.get("model_state_dict")
    if not isinstance(config_data, dict) or not isinstance(state, dict):
        raise ValueError("Checkpoint configuration or model weights are missing.")
    try:
        config = ARIAConfig(**config_data)
        model = ARIAModel(config).to(device)
        model.load_state_dict(state, strict=True)
    except (TypeError, ValueError, RuntimeError) as exc:
        raise ValueError(f"Checkpoint model data is invalid: {exc}") from exc
    model.eval()
    return model


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, default=Path("checkpoints/aria-small.pt"))
    parser.add_argument("--prompt", help="One prompt; otherwise enter independent prompts interactively.")
    parser.add_argument("--max-new-tokens", type=int, default=120)
    parser.add_argument("--temperature", type=float, default=0.8)
    parser.add_argument("--top-k", type=int, default=40, help="Use 0 to disable top-k filtering.")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    if not 0 <= args.max_new_tokens <= 2048:
        parser.error("--max-new-tokens must be between 0 and 2,048")
    if not math.isfinite(args.temperature) or args.temperature <= 0:
        parser.error("--temperature must be a finite number greater than zero")
    if args.top_k < 0:
        parser.error("--top-k must be zero (disabled) or positive")

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    try:
        model = load_model(args.checkpoint, device)
    except ValueError as exc:
        parser.error(str(exc))

    tokenizer = ByteTokenizer()
    torch.manual_seed(args.seed)
    top_k = args.top_k or None
    print(
        "ARIA’s own local research checkpoint. This model produces raw text continuations; "
        "it is not instruction-tuned or retrieval-grounded and may produce incorrect content."
    )
    if args.prompt is not None:
        prompts = [args.prompt]
    else:
        print("Enter a prompt; type 'çık' to finish. Each prompt is independent.")
        prompts = None

    while True:
        prompt = prompts[0] if prompts is not None else input("\nPrompt: ")
        if prompt.strip().casefold() in {"çık", "exit", "quit"}:
            return 0
        if not prompt.strip():
            if prompts is not None:
                parser.error("--prompt must not be empty")
            continue
        try:
            result = generate(
                model,
                tokenizer,
                prompt,
                max_new_tokens=args.max_new_tokens,
                temperature=args.temperature,
                top_k=top_k,
            )
        except (RuntimeError, ValueError) as exc:
            print(f"Generation failed: {exc}")
            return 2
        print("\n" + result)
        if prompts is not None:
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
