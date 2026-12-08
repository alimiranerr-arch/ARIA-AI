import pytest
import torch

from aria.vision import ARIAVisionEncoder


def test_vision_encoder_returns_patch_tokens():
    encoder = ARIAVisionEncoder(
        image_channels=3, patch_size=8, vision_width=32, output_width=64
    )
    images = torch.randn(2, 3, 32, 24)

    tokens = encoder(images)

    assert tokens.shape == (2, 12, 64)


def test_vision_encoder_supports_gradient_updates():
    encoder = ARIAVisionEncoder(patch_size=8, vision_width=32, output_width=48)
    images = torch.randn(2, 3, 16, 16)

    tokens = encoder(images)
    tokens.square().mean().backward()

    assert all(
        parameter.grad is None or torch.isfinite(parameter.grad).all()
        for parameter in encoder.parameters()
    )


def test_vision_encoder_rejects_invalid_image_shape():
    encoder = ARIAVisionEncoder(patch_size=8)
    with pytest.raises(ValueError, match="shape"):
        encoder(torch.randn(3, 32, 32))


def test_vision_encoder_rejects_dimensions_not_divisible_by_patch_size():
    encoder = ARIAVisionEncoder(patch_size=8)
    with pytest.raises(ValueError, match="divisible"):
        encoder(torch.randn(1, 3, 30, 32))
