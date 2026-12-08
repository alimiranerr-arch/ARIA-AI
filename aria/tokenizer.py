"""A tiny byte-level tokenizer baseline (not a trained subword tokenizer).

UTF-8 bytes let the prototype represent Turkish and English without an
external vocabulary. This is simple and robust, but often uses longer
sequences than a trained subword tokenizer.
"""


class ByteTokenizer:
    vocab_size = 256

    def encode(self, text: str) -> list[int]:
        return list(text.encode("utf-8"))

    def decode(self, token_ids: list[int]) -> str:
        values = bytes(int(token_id) for token_id in token_ids)
        return values.decode("utf-8", errors="replace")
