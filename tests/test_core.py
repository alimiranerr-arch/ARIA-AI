import torch

from aria.config import ARIAConfig
from aria.model import ARIAModel
from aria.tokenizer import ByteTokenizer


def test_byte_tokenizer_round_trip_turkish_and_english():
    tokenizer = ByteTokenizer()
    text = "Merhaba ARIA! Hello, world. Ç ğ İ ş ö ü"
    assert tokenizer.decode(tokenizer.encode(text)) == text


def test_model_output_shape_and_loss():
    config = ARIAConfig(max_seq_len=16, d_model=32, n_heads=4, n_layers=2, dropout=0.0)
    model = ARIAModel(config)
    tokens = torch.randint(0, config.vocab_size, (2, 12))
    logits, loss = model(tokens, tokens)
    assert logits.shape == (2, 12, config.vocab_size)
    assert loss is not None and torch.isfinite(loss)
