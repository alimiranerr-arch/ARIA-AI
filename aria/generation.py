"""Autoregressive text generation for the byte-level ARIA prototype."""

import torch

from aria.model import ARIAModel
from aria.tokenizer import ByteTokenizer


@torch.no_grad()
def generate(
    model: ARIAModel,
    tokenizer: ByteTokenizer,
    prompt: str,
    max_new_tokens: int = 80,
    temperature: float = 1.0,
    top_k: int | None = 40,
) -> str:
    """Generate a continuation; this is a prototype sampler, not chat alignment."""
    if max_new_tokens < 0:
        raise ValueError("max_new_tokens must be non-negative")
    if temperature <= 0:
        raise ValueError("temperature must be greater than zero")
    if top_k is not None and top_k < 1:
        raise ValueError("top_k must be at least 1 or None")

    token_ids = tokenizer.encode(prompt)
    if not token_ids:
        raise ValueError("prompt must contain at least one UTF-8 byte")

    device = next(model.parameters()).device
    generated = torch.tensor([token_ids], dtype=torch.long, device=device)
    was_training = model.training
    model.eval()
    try:
        for _ in range(max_new_tokens):
            context = generated[:, -model.config.max_seq_len :]
            logits, _ = model(context)
            next_logits = logits[:, -1, :] / temperature

            if top_k is not None:
                k = min(top_k, next_logits.size(-1))
                threshold = torch.topk(next_logits, k).values[:, -1, None]
                next_logits = next_logits.masked_fill(
                    next_logits < threshold, float("-inf")
                )

            probabilities = torch.softmax(next_logits, dim=-1)
            next_token = torch.multinomial(probabilities, num_samples=1)
            generated = torch.cat((generated, next_token), dim=1)
    finally:
        model.train(was_training)

    return tokenizer.decode(generated[0].tolist())
