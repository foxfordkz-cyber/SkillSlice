"""Run external out-of-domain checks offline, returning aggregate counts only."""

import argparse
import csv
import gzip
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

from skillslice.cli import DEFAULT
from skillslice.core import Pack
from skillslice.routing import assess, signals, suggest, words

FILES = {
    "en": (
        "en.json.gz",
        "6dd692a9c188f395956b0534b70486c8ed959fd6d7e50d26d419ff169d213894",
    ),
    "ru": (
        "ru.json.gz",
        "231fff953f9539224d5af0c5042e68b09c09e259fe30e3543694fe4182054c28",
    ),
    "kk": (
        "kk.tsv",
        "16b40d7a3c0a3be482f3bea949d3297ccdd13e42042683ffd298f8b6e469508a",
    ),
}


def texts(path, locale):
    if locale == "kk":
        with path.open(encoding="utf-8", newline="") as handle:
            for row in csv.reader(handle, delimiter="\t", quoting=csv.QUOTE_NONE):
                if len(row) != 7:
                    raise ValueError("Unexpected FLEURS schema")
                yield row[3], None
    else:
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            for row in handle:
                obj = json.loads(row)
                if obj["lang"] != locale:
                    raise ValueError("Unexpected MASSIVE language")
                yield obj["text"], obj["label_text"]


def evaluate(directory):
    available = Pack.load(DEFAULT)
    report = {}
    for locale, (filename, expected_hash) in FILES.items():
        path = directory / filename
        if path.stat().st_size > 4_000_000:
            raise ValueError("Unexpected dataset file size")
        digest = sha256(path.read_bytes()).hexdigest()
        if digest != expected_hash:
            raise ValueError(f"Dataset checksum mismatch: {locale}")
        stats = Counter()
        baseline_profiles = Counter()
        strict_profiles = Counter()
        old_gate_labels = Counter()
        old_gate_count = 0
        seen = set()
        for text, label in texts(path, locale):
            stats["source_rows"] += 1
            if not text.strip() or len(text) > 512:
                stats["excluded_blank_or_over_limit"] += 1
                continue
            key = " ".join(words(text))
            if key in seen:
                stats["duplicate_normalized"] += 1
                continue
            seen.add(key)
            stats["evaluated"] += 1
            vote = signals(text, available)
            first = min(vote, key=lambda name: (-vote[name], name))
            if vote[first]:
                baseline_profiles[first] += 1
            old = assess(text, available, apply_context_guard=False).profile
            if old:
                old_gate_count += 1
                if label:
                    old_gate_labels[label] += 1
            actual = suggest(text, available)
            if actual:
                strict_profiles[actual] += 1
        report[locale] = {
            "sha256": digest,
            **stats,
            "one_signal_suggestions": sum(baseline_profiles.values()),
            "gate_suggestions": sum(strict_profiles.values()),
            "previous_gate_suggestions": old_gate_count,
            "previous_gate_intent_labels": dict(sorted(old_gate_labels.items())),
            "one_signal_profiles": dict(sorted(baseline_profiles.items())),
            "gate_profiles": dict(sorted(strict_profiles.items())),
        }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "directory", type=Path, help="Directory containing pinned dataset files"
    )
    opts = parser.parse_args()
    print(json.dumps(evaluate(opts.directory), indent=2, sort_keys=True))
