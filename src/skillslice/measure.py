"""Local measurement with a byte fallback and optional offline tokenizer."""

from pathlib import Path

from .core import PackError, byte_count


def counter(tokenizer: Path | None):
    if tokenizer is None:
        return byte_count, "utf8_bytes"

    try:
        from tokenizers import Tokenizer

        if not tokenizer.is_file():
            raise PackError("Tokenizer must be a local file")
        encoder = Tokenizer.from_file(str(tokenizer))
        # Serialized tokenizers may feature truncation or padding by default.
        encoder.no_truncation()
        encoder.no_padding()
    except Exception as exc:
        raise PackError(
            "Cannot load local tokenizer; install skillslice[tokens]"
        ) from exc

    def count(text):
        return len(encoder.encode(text, add_special_tokens=False).ids)

    return count, "local_tokenizer_tokens"
