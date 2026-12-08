"""Compare tokenizer efficiency on a user-supplied UTF-8 text sample.

This measures sequence length only. It does not measure tokenization quality,
language understanding, or model performance.
"""
import argparse
import json
from pathlib import Path

from aria.tokenizer import ByteTokenizer


def benchmark_text(text: str, tokenizer) -> dict[str, int | float]:
    """Return basic size metrics for a tokenizer-compatible object."""
    token_ids = tokenizer.encode(text)
    character_count = len(text)
    utf8_byte_count = len(text.encode("utf-8"))
    token_count = len(token_ids)
    return {
        "character_count": character_count,
        "utf8_byte_count": utf8_byte_count,
        "token_count": token_count,
        "tokens_per_character": round(token_count / character_count, 4)
        if character_count else 0.0,
        "tokens_per_utf8_byte": round(token_count / utf8_byte_count, 4)
        if utf8_byte_count else 0.0,
    }


def compare_tokenizers(text: str, tokenizers: dict[str, object]) -> dict[str, dict]:
    """Compare tokenizer sequence lengths against the byte-level baseline."""
    if "ByteTokenizer" not in tokenizers:
        raise ValueError("tokenizers must include a ByteTokenizer baseline")
    reports = {
        name: benchmark_text(text, tokenizer)
        for name, tokenizer in tokenizers.items()
    }
    baseline_count = reports["ByteTokenizer"]["token_count"]
    for report in reports.values():
        count = report["token_count"]
        report["token_savings_percent_vs_byte"] = round(
            (baseline_count - count) / baseline_count * 100, 4
        ) if baseline_count else 0.0
    return reports


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--text-file", type=Path, required=True)
    args = parser.parse_args()
    if not args.text_file.is_file():
        raise SystemExit(f"Text file not found: {args.text_file}")
    text = args.text_file.read_text(encoding="utf-8")
    report = {
        "tokenizer": "ByteTokenizer",
        "vocab_size": ByteTokenizer.vocab_size,
        "metrics": benchmark_text(text, ByteTokenizer()),
        "interpretation": (
            "Sequence-length baseline only; this is not a quality or capability score."
        ),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
