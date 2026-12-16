"""Generate a raw caption continuation from an ARIA multimodal checkpoint."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import torch

from aria.config import ARIAConfig
from aria.model import ARIAModel
from aria.multimodal import ARIAMultimodalModel
from aria.vision import ARIAVisionEncoder
from training.train_multimodal import BOS, EOS, _image_tensor


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, default=Path("checkpoints/aria-vision-small.pt"))
    parser.add_argument("--image", type=Path, required=True, help="Local image to condition on.")
    parser.add_argument("--prompt", default="A picture of")
    parser.add_argument("--max-new-tokens", type=int, default=120)
    parser.add_argument("--temperature", type=float, default=0.8)
    args = parser.parse_args()

    if args.max_new_tokens < 1 or not math.isfinite(args.temperature) or args.temperature <= 0:
        parser.error("max-new-tokens and temperature must be positive.")
    if not args.checkpoint.is_file() or not args.image.is_file():
        parser.error("Checkpoint and image must be existing local files.")

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    checkpoint = torch.load(args.checkpoint, map_location=device, weights_only=True)
    if checkpoint.get("model_type") != "aria_multimodal_image_caption":
        parser.error("Checkpoint is not an ARIA image-caption model.")
    config = ARIAConfig(**checkpoint["config"])
    language_model = ARIAModel(config)
    vision = ARIAVisionEncoder(
        patch_size=checkpoint["patch_size"],
        vision_width=checkpoint["vision_width"],
        output_width=config.d_model,
    )
    model = ARIAMultimodalModel(language_model, vision).to(device)
    model.load_state_dict(checkpoint["model_state_dict"])
    model.eval()

    image_size = checkpoint["image_size"]
    image = _image_tensor(args.image.resolve(strict=True), image_size).unsqueeze(0).to(device)
    special = checkpoint["special_tokens"]
    bos, eos = int(special["bos"]), int(special["eos"])
    prompt = list(args.prompt.encode("utf-8"))
    input_ids = [bos, *prompt]
    max_text_length = config.max_seq_len - (image_size // checkpoint["patch_size"]) ** 2
    if len(input_ids) > max_text_length:
        parser.error("Prompt is too long for this checkpoint.")

    with torch.no_grad():
        for _ in range(args.max_new_tokens):
            tokens = torch.tensor([input_ids], dtype=torch.long, device=device)
            logits, _ = model(image, tokens)
            next_logits = logits[0, -1] / args.temperature
            next_logits[bos] = float("-inf")
            next_logits[int(special["pad"])] = float("-inf")
            next_id = int(torch.multinomial(torch.softmax(next_logits, dim=-1), 1).item())
            if next_id == eos:
                break
            input_ids.append(next_id)
            if len(input_ids) >= max_text_length:
                break

    continuation = bytes(token for token in input_ids[1 + len(prompt):] if token < 256)
    print(continuation.decode("utf-8", errors="replace"))
    print("Raw research caption only; quality depends on the approved local training corpus.")


if __name__ == "__main__":
    main()
