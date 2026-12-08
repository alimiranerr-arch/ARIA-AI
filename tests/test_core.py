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



def test_byte_tokenizer_handles_empty_text_and_multilingual_symbols():
    tokenizer = ByteTokenizer()
    for text in ("", "Türkçe karakterler: çğıöşü", "English text", "🙂 🚀"):
        assert tokenizer.decode(tokenizer.encode(text)) == text


def test_model_supports_a_training_step():
    config = ARIAConfig(max_seq_len=8, d_model=32, n_heads=4, n_layers=1, dropout=0.0)
    model = ARIAModel(config)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3)
    inputs = torch.randint(0, config.vocab_size, (2, 8))
    targets = torch.randint(0, config.vocab_size, (2, 8))

    _, loss = model(inputs, targets)
    assert loss is not None
    optimizer.zero_grad()
    loss.backward()
    optimizer.step()

    assert all(parameter.grad is None or torch.isfinite(parameter.grad).all()
               for parameter in model.parameters())
