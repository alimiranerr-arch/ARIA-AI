import pytest
import torch

from aria.media.diffusion import (
    ARIADiffusionProcess,
    ARIAImageDenoiser,
    sinusoidal_time_embedding,
)


def make_model():
    return ARIAImageDenoiser(
        image_channels=3,
        base_channels=8,
        time_embedding_width=16,
    )


def test_time_embedding_shape_and_validation():
    steps = torch.tensor([0, 3, 9])
    assert sinusoidal_time_embedding(steps, 16).shape == (3, 16)
    with pytest.raises(ValueError, match="even"):
        sinusoidal_time_embedding(steps, 15)


def test_denoiser_supports_odd_image_dimensions():
    model = make_model()
    images = torch.randn(2, 3, 31, 29)
    steps = torch.tensor([2, 7])
    assert model(images, steps).shape == images.shape


def test_diffusion_training_loss_backpropagates():
    model = make_model()
    process = ARIADiffusionProcess(timesteps=8)
    images = torch.randn(2, 3, 16, 16).clamp(-1, 1)
    loss = process.training_loss(model, images)
    assert loss.ndim == 0
    assert torch.isfinite(loss)
    loss.backward()
    assert any(
        parameter.grad is not None and torch.isfinite(parameter.grad).all()
        for parameter in model.parameters()
    )


def test_add_noise_rejects_out_of_range_steps():
    process = ARIADiffusionProcess(timesteps=8)
    images = torch.zeros(1, 3, 8, 8)
    with pytest.raises(ValueError, match="outside"):
        process.add_noise(images, torch.tensor([8]))


def test_sampler_returns_bounded_images_and_restores_mode():
    model = make_model()
    model.train()
    process = ARIADiffusionProcess(timesteps=3)
    generator = torch.Generator().manual_seed(12)
    samples = process.sample(
        model, (1, 3, 8, 8), device="cpu", generator=generator
    )
    assert samples.shape == (1, 3, 8, 8)
    assert torch.all(samples >= -1)
    assert torch.all(samples <= 1)
    assert model.training


def test_sampler_rejects_channel_mismatch():
    model = make_model()
    process = ARIADiffusionProcess(timesteps=3)
    with pytest.raises(ValueError, match="channel"):
        process.sample(model, (1, 1, 8, 8))
