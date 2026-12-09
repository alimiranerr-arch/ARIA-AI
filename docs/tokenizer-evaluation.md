# Tokenizer evaluation protocol

## Purpose

Compare the sequence efficiency of the UTF-8 byte baseline with a future
Turkish-English subword tokenizer. A lower token count can reduce sequence
length, but it does not by itself prove better language modeling.

## Dataset rules

- Use only a reviewed, approved evaluation sample whose terms permit this use.
- Keep evaluation text separate from tokenizer training text.
- Never include private conversations, personal records, or secrets.
- Record the sample version, source, license, review date, and SHA-256 hash.
- Keep Turkish and English examples separately identifiable; report each
  language independently as well as the combined result.
- Use the exact same text and preprocessing for every tokenizer.

## Measurements

For each language and for the combined sample, record:

1. Character count and UTF-8 byte count.
2. Token count and tokens per character.
3. Token savings relative to `ByteTokenizer`.
4. Vocabulary size and unknown-token rate, when applicable.
5. Encode/decode round-trip success.
6. Encoding throughput on the same machine and software environment.

The current `training/benchmark_tokenizer.py` reports sequence-length metrics
for each language-labelled sample and for the combined text. Example:

```bash
python -m training.benchmark_tokenizer --sample tr=data/eval_tr.txt --sample en=data/eval_en.txt
```

The legacy `--text-file PATH` option remains available for a single,
unlabelled sample. The command-line entry point currently reports only the
byte baseline; it does not load or train a subword tokenizer yet.

## Fair comparison checklist

- [ ] Freeze and hash the evaluation sample before comparing tokenizers.
- [ ] Train any learned tokenizer only on approved training text, never on the
      held-out evaluation sample.
- [ ] Use matching normalization and whitespace handling.
- [ ] Report Turkish, English, and combined results separately.
- [ ] Include vocabulary size and round-trip checks; do not optimize token count
      alone.
- [ ] Publish the tokenizer configuration and software versions.

## Interpretation

Token savings are a compression/sequence-length measurement, not a quality
score. A tokenizer with fewer tokens may still split meaningful Turkish
morphemes poorly, produce worse round trips, or reduce downstream model
quality. Final selection requires held-out language-model evaluation after
training, not token-count results alone.
