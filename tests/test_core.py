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

    assert all(
        parameter.grad is None or torch.isfinite(parameter.grad).all()
        for parameter in model.parameters()
    )


def test_generation_returns_prompt_and_generated_bytes():
    from aria.generation import generate

    config = ARIAConfig(max_seq_len=8, d_model=32, n_heads=4, n_layers=1, dropout=0.0)
    model = ARIAModel(config)
    tokenizer = ByteTokenizer()

    result = generate(
        model, tokenizer, "Hi", max_new_tokens=3, temperature=1.0, top_k=1
    )
    assert result.startswith("Hi")
    assert len(tokenizer.encode(result)) == len(tokenizer.encode("Hi")) + 3
    assert model.training


def test_generation_rejects_empty_prompt():
    import pytest
    from aria.generation import generate

    model = ARIAModel(
        ARIAConfig(max_seq_len=8, d_model=32, n_heads=4, n_layers=1)
    )
    with pytest.raises(ValueError, match="prompt"):
        generate(model, ByteTokenizer(), "")


def test_validation_evaluation_returns_finite_loss_and_restores_mode():
    from training.evaluate import evaluate_tokens

    model = ARIAModel(
        ARIAConfig(max_seq_len=8, d_model=32, n_heads=4, n_layers=1, dropout=0.0)
    )
    tokens = torch.tensor(ByteTokenizer().encode("ARIA validation text Türkçe"))
    model.train()
    loss = evaluate_tokens(model, tokens, seq_len=8)

    assert torch.isfinite(torch.tensor(loss))
    assert model.training


def test_validation_evaluation_rejects_too_short_data():
    import pytest
    from training.evaluate import evaluate_tokens

    model = ARIAModel(
        ARIAConfig(max_seq_len=8, d_model=32, n_heads=4, n_layers=1)
    )
    with pytest.raises(ValueError, match="at least two"):
        evaluate_tokens(model, torch.tensor([65]), seq_len=8)
