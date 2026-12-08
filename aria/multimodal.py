"""Experimental bridge that lets ARIA text tokens attend to image patch tokens.

The vision encoder is randomly initialized. This is a multimodal architecture
prototype, not a trained image-understanding model.
"""

import torch
from torch import nn

from aria.model import ARIAModel
from aria.vision import ARIAVisionEncoder


class ARIAMultimodalModel(nn.Module):
    """Prepend image tokens so the causal text model can condition on an image."""

    def __init__(
        self,
        language_model: ARIAModel,
        vision_encoder: ARIAVisionEncoder | None = None,
    ) -> None:
        super().__init__()
        self.language_model = language_model
        self.vision_encoder = vision_encoder or ARIAVisionEncoder(
            output_width=language_model.config.d_model
        )
        self.image_type_embedding = nn.Parameter(
            torch.zeros(1, 1, language_model.config.d_model)
        )

    def forward(
        self,
        images: torch.Tensor,
        input_ids: torch.Tensor,
        targets: torch.Tensor | None = None,
    ) -> tuple[torch.Tensor, torch.Tensor | None]:
        if input_ids.ndim != 2:
            raise ValueError("input_ids must have shape [batch, sequence]")
        if images.shape[0] != input_ids.shape[0]:
            raise ValueError("images and input_ids must have the same batch size")

        image_tokens = self.vision_encoder(images) + self.image_type_embedding
        text_tokens = self.language_model.token_embedding(input_ids)
        combined = torch.cat((image_tokens, text_tokens), dim=1)

        if combined.shape[1] > self.language_model.config.max_seq_len:
            raise ValueError(
                "combined image and text sequence exceeds configured max_seq_len"
            )

        positions = torch.arange(combined.shape[1], device=input_ids.device).unsqueeze(0)
        x = self.language_model.dropout(
            combined + self.language_model.position_embedding(positions)
        )
        for block in self.language_model.blocks:
            x = block(x)

        text_hidden = self.language_model.final_norm(x[:, image_tokens.shape[1] :, :])
        logits = self.language_model.lm_head(text_hidden)

        loss = None
        if targets is not None:
            if targets.shape != input_ids.shape:
                raise ValueError("targets must have the same shape as input_ids")
            loss = nn.functional.cross_entropy(
                logits.reshape(-1, logits.size(-1)), targets.reshape(-1)
            )
        return logits, loss
