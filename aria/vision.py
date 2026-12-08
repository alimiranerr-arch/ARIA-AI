"""A small vision encoder initialized from scratch for ARIA experiments.

This module converts image tensors into a sequence of patch embeddings. It is
an architectural building block, not a trained image-understanding system.
"""

import torch
from torch import nn


class ARIAVisionEncoder(nn.Module):
    """Split images into patches and project them into the language-model width."""

    def __init__(
        self,
        image_channels: int = 3,
        patch_size: int = 16,
        vision_width: int = 128,
        output_width: int = 128,
    ) -> None:
        super().__init__()
        if image_channels <= 0 or patch_size <= 0:
            raise ValueError("image_channels and patch_size must be positive")
        if vision_width <= 0 or output_width <= 0:
            raise ValueError("vision_width and output_width must be positive")

        self.image_channels = image_channels
        self.patch_size = patch_size
        self.patch_projection = nn.Conv2d(
            image_channels,
            vision_width,
            kernel_size=patch_size,
            stride=patch_size,
        )
        self.norm = nn.LayerNorm(vision_width)
        self.output_projection = nn.Linear(vision_width, output_width)

    def forward(self, images: torch.Tensor) -> torch.Tensor:
        """Return image tokens shaped [batch, patch_count, output_width]."""
        if images.ndim != 4:
            raise ValueError("images must have shape [batch, channels, height, width]")
        batch, channels, height, width = images.shape
        if channels != self.image_channels:
            raise ValueError(f"expected {self.image_channels} image channels")
        if height < self.patch_size or width < self.patch_size:
            raise ValueError("image height and width must be at least one patch")
        if height % self.patch_size or width % self.patch_size:
            raise ValueError("image height and width must be divisible by patch_size")

        patches = self.patch_projection(images)
        patches = patches.flatten(2).transpose(1, 2)
        return self.output_projection(self.norm(patches))
