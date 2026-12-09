"""Compare tokenizer efficiency on user-supplied UTF-8 text samples.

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


def benchmark_samples(samples: dict[str, str], tokenizer) -> dict[str, dict]:
    """Report each language separately and a combined sample."""
    if not samples:
        raise ValueError("at least one language sample is required")
    if any(not language.strip() for language in samples):
        raise ValueError("sample language labels must not be empty")
    reports = {
        language: benchmark_text(text, tokenizer)
        for language, text in sorted(samples.items())
    }
    combined_text = chr(10).join(samples[language] for language in sorted(samples))
    reports["combined"] = benchmark_text(combined_text, tokenizer)
    return reports


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--text-file",
        type=Path,
        help="Legacy single-sample input; prefer --sample tr=PATH and --sample en=PATH",
    )
    parser.add_argument(
        "--sample",
        action="append",
        default=[],
        metavar="LANG=PATH",
        help="Language-labelled sample file; may be supplied more than once",
    )
    args = parser.parse_args()

    samples = {}
    if args.text_file is not None:
        if args.sample:
            parser.error("--text-file cannot be combined with --sample")
        if not args.text_file.is_file():
            raise SystemExit(f"Text file not found: {args.text_file}")
        samples["unspecified"] = args.text_file.read_text(encoding="utf-8")
    else:
        if not args.sample:
            parser.error("provide --sample LANG=PATH (or legacy --text-file)")
        for item in args.sample:
            if "=" not in item:
                parser.error(f"invalid --sample {item!r}; expected LANG=PATH")
            language, raw_path = item.split("=", 1)
            path = Path(raw_path)
            if not language.strip() or not path.is_file():
                raise SystemExit(f"Invalid language label or text file: {item}")
            if language in samples:
                parser.error(f"duplicate language sample: {language}")
            samples[language] = path.read_text(encoding="utf-8")

    report = {
        "tokenizer": "ByteTokenizer",
        "vocab_size": ByteTokenizer.vocab_size,
        "metrics_by_language": benchmark_samples(samples, ByteTokenizer()),
        "interpretation": (
            "Sequence-length baseline only; this is not a quality or capability score."
        ),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
