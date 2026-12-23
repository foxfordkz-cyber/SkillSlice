"""Local measurement with a byte fallback and optional offline tokenizer."""

from pathlib import Path

from .core import PackError, byte_count, located


def counter(tokenizer: Path | None):
    if tokenizer is None:
        return byte_count, "utf8_bytes"

    try:
        from tokenizers import Tokenizer
    except ImportError as exc:
        raise PackError(
            "--tokenizer needs an optional package."
            " Fix: python -m pip install 'skillslice[tokens]'"
        ) from exc
    if not tokenizer.is_file():
        raise located(
            tokenizer,
            None,
            "tokenizer file not found",
            "pass the path of a local tokenizer.json",
            public="Cannot load local tokenizer",
        )
    try:
        encoder = Tokenizer.from_file(str(tokenizer))
        # Serialized tokenizers may feature truncation or padding by default.
        encoder.no_truncation()
        encoder.no_padding()
    except Exception as exc:
        raise located(
            tokenizer,
            None,
            "this file is not a tokenizer that the tokenizers package can load",
            "use the tokenizer.json published with your model",
            public="Cannot load local tokenizer",
        ) from exc

    def count(text):
        return len(encoder.encode(text, add_special_tokens=False).ids)

    return count, "local_tokenizer_tokens"
