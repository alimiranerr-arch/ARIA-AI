import pytest
import torch

from aria.config import ARIAConfig
from aria.model import ARIAModel
from aria.multimodal import ARIAMultimodalModel
from aria.vision import ARIAVisionEncoder


def make_model():
    config = ARIAConfig(
        vocab_size=256, max_seq_len=32, d_model=32, n_heads=4, n_layers=1, dropout=0.0
    )
    language_model = ARIAModel(config)
    vision_encoder = ARIAVisionEncoder(
        patch_size=8, vision_width=32, output_width=config.d_model
    )
    return ARIAMultimodalModel(language_model, vision_encoder)


def test_multimodal_model_returns_logits_and_loss():
    model = make_model()
    images = torch.randn(2, 3, 16, 16)
    input_ids = torch.randint(0, 256, (2, 8))
    logits, loss = model(images, input_ids, input_ids)

    assert logits.shape == (2, 8, 256)
    assert loss is not None and torch.isfinite(loss)


def test_multimodal_model_backpropagates_to_vision_encoder():
    model = make_model()
    images = torch.randn(2, 3, 16, 16)
    input_ids = torch.randint(0, 256, (2, 8))
    _, loss = model(images, input_ids, input_ids)
    assert loss is not None
    loss.backward()

    gradients = [p.grad for p in model.vision_encoder.parameters()]
    assert any(g is not None and torch.isfinite(g).all() for g in gradients)


def test_multimodal_model_rejects_mismatched_batch_sizes():
    model = make_model()
    with pytest.raises(ValueError, match="same batch size"):
        model(torch.randn(2, 3, 16, 16), torch.randint(0, 256, (1, 8)))


def test_multimodal_model_rejects_sequence_overflow():
    model = make_model()
    images = torch.randn(1, 3, 16, 16)  # four image tokens
    input_ids = torch.randint(0, 256, (1, 29))
    with pytest.raises(ValueError, match="max_seq_len"):
        model(images, input_ids)
