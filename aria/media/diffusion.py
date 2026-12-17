"""Small from-scratch DDPM image denoiser for ARIA research.

This is an unconditional pixel-space research baseline. It is not yet a
text-to-image or video-generation model and has no pretrained weights.
"""

from __future__ import annotations

import math

import torch
from torch import nn
from torch.nn import functional as F


def _group_count(channels: int, maximum: int = 8) -> int:
    """Choose a GroupNorm group count that divides the channel width."""
    for groups in range(min(maximum, channels), 0, -1):
        if channels % groups == 0:
            return groups
    return 1


def sinusoidal_time_embedding(timesteps: torch.Tensor, width: int) -> torch.Tensor:
    """Encode integer diffusion steps as sinusoidal vectors."""
    if timesteps.ndim != 1:
        raise ValueError("timesteps must have shape [batch]")
    if width < 4 or width % 2:
        raise ValueError("time embedding width must be even and at least 4")

    half = width // 2
    frequencies = torch.exp(
        -math.log(10000.0)
        * torch.arange(half, device=timesteps.device, dtype=torch.float32)
        / max(half - 1, 1)
    )
    angles = timesteps.to(torch.float32).unsqueeze(1) * frequencies.unsqueeze(0)
    return torch.cat((torch.sin(angles), torch.cos(angles)), dim=1)


class TimeResidualBlock(nn.Module):
    """Residual convolution block conditioned on a diffusion timestep."""

    def __init__(self, in_channels: int, out_channels: int, time_width: int) -> None:
        super().__init__()
        self.norm1 = nn.GroupNorm(_group_count(in_channels), in_channels)
        self.conv1 = nn.Conv2d(in_channels, out_channels, kernel_size=3, padding=1)
        self.time_projection = nn.Linear(time_width, out_channels)
        self.norm2 = nn.GroupNorm(_group_count(out_channels), out_channels)
        self.conv2 = nn.Conv2d(out_channels, out_channels, kernel_size=3, padding=1)
        self.skip = (
            nn.Identity()
            if in_channels == out_channels
            else nn.Conv2d(in_channels, out_channels, kernel_size=1)
        )

    def forward(self, features: torch.Tensor, time_embedding: torch.Tensor) -> torch.Tensor:
        hidden = self.conv1(F.silu(self.norm1(features)))
        hidden = hidden + self.time_projection(F.silu(time_embedding))[:, :, None, None]
        hidden = self.conv2(F.silu(self.norm2(hidden)))
        return hidden + self.skip(features)


class ARIAImageDenoiser(nn.Module):
    """Compact U-Net that predicts noise in an RGB image tensor.

    Inputs are normalized image tensors in [-1, 1], shaped [batch, 3, height,
    width]. Spatial dimensions may be odd; the up path aligns to its skip tensor.
    """

    def __init__(
        self,
        image_channels: int = 3,
        base_channels: int = 32,
        time_embedding_width: int = 128,
    ) -> None:
        super().__init__()
        if image_channels <= 0 or base_channels <= 0:
            raise ValueError("image_channels and base_channels must be positive")
        if time_embedding_width < 4 or time_embedding_width % 2:
            raise ValueError("time_embedding_width must be even and at least 4")

        self.image_channels = image_channels
        self.time_embedding_width = time_embedding_width
        self.time_mlp = nn.Sequential(
            nn.Linear(time_embedding_width, time_embedding_width * 2),
            nn.SiLU(),
            nn.Linear(time_embedding_width * 2, time_embedding_width),
        )
        self.input_projection = nn.Conv2d(
            image_channels, base_channels, kernel_size=3, padding=1
        )
        self.down_block = TimeResidualBlock(
            base_channels, base_channels, time_embedding_width
        )
        self.downsample = nn.Conv2d(
            base_channels, base_channels * 2, kernel_size=3, stride=2, padding=1
        )
        self.middle_block = TimeResidualBlock(
            base_channels * 2, base_channels * 2, time_embedding_width
        )
        self.up_projection = nn.Conv2d(
            base_channels * 2, base_channels, kernel_size=3, padding=1
        )
        self.up_block = TimeResidualBlock(
            base_channels * 2, base_channels, time_embedding_width
        )
        self.output_norm = nn.GroupNorm(_group_count(base_channels), base_channels)
        self.output_projection = nn.Conv2d(
            base_channels, image_channels, kernel_size=3, padding=1
        )

    def forward(self, noisy_images: torch.Tensor, timesteps: torch.Tensor) -> torch.Tensor:
        if noisy_images.ndim != 4:
            raise ValueError("noisy_images must have shape [batch, channels, height, width]")
        batch, channels, height, width = noisy_images.shape
        if channels != self.image_channels:
            raise ValueError(f"expected {self.image_channels} image channels")
        if height < 2 or width < 2:
            raise ValueError("image height and width must both be at least 2")
        if timesteps.shape != (batch,):
            raise ValueError("timesteps must have shape [batch]")

        time = self.time_mlp(
            sinusoidal_time_embedding(timesteps, self.time_embedding_width)
        )
        skip = self.down_block(self.input_projection(noisy_images), time)
        hidden = self.downsample(skip)
        hidden = self.middle_block(hidden, time)
        hidden = F.interpolate(hidden, size=skip.shape[-2:], mode="nearest")
        hidden = self.up_projection(hidden)
        hidden = self.up_block(torch.cat((hidden, skip), dim=1), time)
        return self.output_projection(F.silu(self.output_norm(hidden)))


class ARIADiffusionProcess(nn.Module):
    """DDPM noise schedule, training objective, and ancestral sampler."""

    def __init__(
        self,
        timesteps: int = 1000,
        beta_start: float = 1e-4,
        beta_end: float = 2e-2,
    ) -> None:
        super().__init__()
        if timesteps < 2:
            raise ValueError("timesteps must be at least 2")
        if not 0.0 < beta_start < beta_end < 1.0:
            raise ValueError("betas must satisfy 0 < beta_start < beta_end < 1")

        betas = torch.linspace(beta_start, beta_end, timesteps, dtype=torch.float32)
        alphas = 1.0 - betas
        alpha_cumulative = torch.cumprod(alphas, dim=0)
        previous = F.pad(alpha_cumulative[:-1], (1, 0), value=1.0)
        posterior_variance = betas * (1.0 - previous) / (1.0 - alpha_cumulative)

        self.timesteps = timesteps
        self.register_buffer("betas", betas)
        self.register_buffer("alphas", alphas)
        self.register_buffer("alpha_cumulative", alpha_cumulative)
        self.register_buffer("posterior_variance", posterior_variance)

    @staticmethod
    def _extract(values: torch.Tensor, timesteps: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
        selected = values.to(device=timesteps.device).gather(0, timesteps)
        return selected.reshape(target.shape[0], *((1,) * (target.ndim - 1)))

    def add_noise(
        self,
        clean_images: torch.Tensor,
        timesteps: torch.Tensor,
        noise: torch.Tensor | None = None,
    ) -> tuple[torch.Tensor, torch.Tensor]:
        if clean_images.ndim != 4:
            raise ValueError("clean_images must have shape [batch, channels, height, width]")
        if timesteps.shape != (clean_images.shape[0],):
            raise ValueError("timesteps must have shape [batch]")
        if timesteps.dtype != torch.long:
            raise ValueError("timesteps must use torch.long")
        if torch.any(timesteps < 0) or torch.any(timesteps >= self.timesteps):
            raise ValueError("timesteps are outside the configured diffusion schedule")
        if noise is None:
            noise = torch.randn_like(clean_images)
        if noise.shape != clean_images.shape:
            raise ValueError("noise must have the same shape as clean_images")

        signal = self._extract(self.alpha_cumulative.sqrt(), timesteps, clean_images)
        noise_scale = self._extract(
            (1.0 - self.alpha_cumulative).sqrt(), timesteps, clean_images
        )
        return signal * clean_images + noise_scale * noise, noise

    def training_loss(
        self,
        model: ARIAImageDenoiser,
        clean_images: torch.Tensor,
        timesteps: torch.Tensor | None = None,
    ) -> torch.Tensor:
        if timesteps is None:
            timesteps = torch.randint(
                0, self.timesteps, (clean_images.shape[0],), device=clean_images.device
            )
        noisy_images, noise = self.add_noise(clean_images, timesteps)
        predicted_noise = model(noisy_images, timesteps)
        return F.mse_loss(predicted_noise, noise)

    @torch.no_grad()
    def sample(
        self,
        model: ARIAImageDenoiser,
        shape: tuple[int, int, int, int],
        *,
        device: torch.device | str | None = None,
        generator: torch.Generator | None = None,
    ) -> torch.Tensor:
        if len(shape) != 4 or any(not isinstance(size, int) or size <= 0 for size in shape):
            raise ValueError("shape must contain four positive integers")
        if shape[1] != model.image_channels:
            raise ValueError("sample channel count must match the denoiser")
        if device is None:
            device = next(model.parameters()).device
        device = torch.device(device)
        images = torch.randn(shape, device=device, generator=generator)
        was_training = model.training
        model.eval()
        try:
            for step in reversed(range(self.timesteps)):
                current = torch.full((shape[0],), step, device=device, dtype=torch.long)
                predicted_noise = model(images, current)
                beta = self._extract(self.betas, current, images)
                alpha = self._extract(self.alphas, current, images)
                alpha_bar = self._extract(self.alpha_cumulative, current, images)
                mean = (images - beta * predicted_noise / (1.0 - alpha_bar).sqrt()) / alpha.sqrt()
                if step > 0:
                    variance = self._extract(self.posterior_variance, current, images)
                    noise = torch.randn(images.shape, device=device, generator=generator)
                    images = mean + variance.clamp_min(1e-20).sqrt() * noise
                else:
                    images = mean
        finally:
            model.train(was_training)
        return images.clamp(-1.0, 1.0)
