"""Compare an always-select lexical baseline with a conservative gate."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from skillslice.cli import DEFAULT
from skillslice.core import Pack
from skillslice.routing import signals, suggest


def benchmark(items):
    pack = Pack.load(DEFAULT)
    rows = []
    for lang, kind, query, expected in items:
        votes = signals(query, pack)
        baseline = next(iter(sorted(votes, key=lambda key: (-votes[key], key))), None)
        if baseline and votes[baseline] == 0:
            baseline = None
        rows.append(
            {
                "lang": lang,
                "kind": kind,
                "query": query,
                "expected": expected or None,
                "two_signal_before_exclusion": next(
                    iter([name for name, score in votes.items() if score >= 2]), None
                )
                if sum(score >= 2 for score in votes.values()) == 1
                else None,
                "any_signal": baseline,
                "two_signal_gate": suggest(query, pack),
            }
        )
    metric = {}
    for key in ("any_signal", "two_signal_before_exclusion", "two_signal_gate"):
        positives = [r for r in rows if r["expected"]]
        negatives = [r for r in rows if not r["expected"]]
        metric[key] = {
            "correct_positive": sum(r[key] == r["expected"] for r in positives),
            "wrong_positive": sum(
                r[key] is not None and r[key] != r["expected"] for r in positives
            ),
            "positive_abstentions": sum(r[key] is None for r in positives),
            "negative_false_suggestions": sum(r[key] is not None for r in negatives),
            "positive_count": len(positives),
            "negative_count": len(negatives),
        }
    return {
        "fixture_sha256": sha256(
            json.dumps(items, ensure_ascii=False).encode()
        ).hexdigest(),
        "metrics": metric,
        "rows": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fixture", type=Path, default=Path("examples/routing-pilot.json")
    )
    args = parser.parse_args()
    print(
        json.dumps(
            benchmark(json.loads(args.fixture.read_text(encoding="utf-8"))),
            indent=2,
            ensure_ascii=False,
        )
    )
