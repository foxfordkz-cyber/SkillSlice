"""Local scale benchmark for generated packs (no model or provider requests)."""

import argparse
import json
from hashlib import sha256
from math import ceil
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from skillslice.core import Pack, PackError, byte_count, plan

SIZES = (128, 500, 2000)
WORKLOADS = {"selective": ("cohort-00",), "broad": ("synthetic",)}
SHARED = 16


class CountingProxy:
    """Measure full-render byte counting calls without pretending to tokenize."""

    def __init__(self):
        self.calls = 0
        self.input_bytes = 0

    def __call__(self, text):
        length = byte_count(text)
        self.calls += 1
        self.input_bytes += length
        return length


def generate(root: Path, size: int) -> int:
    """Keep depth bounded; many candidates share two layers of prerequisites."""
    manifest = []
    for i in range(size):
        name = f"skill-{i:04d}"
        if i == 0:
            requires = []
        elif i < SHARED:
            requires = ["skill-0000"]
        else:
            requires = [f"skill-{1 + i % (SHARED - 1):04d}"]
        tags = ["shared"] if i < SHARED else ["synthetic", f"cohort-{i % 16:02d}"]
        manifest.append({"id": name, "tags": tags, "requires": requires})
        body = (
            f"Synthetic checklist {i:04d} for a fictional software workflow. "
            "Record the observed outcome, confirm the expected behavior, and review "
            "the result with a colleague before completing the exercise. "
            "Include a short note, a sample, and a concise acceptance check. "
            f"Label the evidence section variation {i % 7}.\n"
        )
        (root / f"{name}.md").write_text(body, encoding="utf-8")
    payload = json.dumps(manifest, separators=(",", ":")).encode("utf-8")
    (root / "pack.json").write_bytes(payload)
    return len(payload)


def summarize(samples):
    ordered = sorted(samples)
    return {
        "median_ms": round(median(ordered) / 1e6, 4),
        "p95_ms": round(ordered[ceil(0.95 * len(ordered)) - 1] / 1e6, 4),
    }


def measure_plan(pack, name, tags, budget, repeats):
    def run():
        return plan(pack, budget, tags=tags, explicit=("skill-0000",))

    warm = run()
    elapsed = []
    for _ in range(repeats):
        start = perf_counter_ns()
        result = run()
        elapsed.append(perf_counter_ns() - start)
        if result.digest != warm.digest:
            raise RuntimeError("Planner produced a non-deterministic digest")
    proxy = CountingProxy()
    counted = plan(pack, budget, tags=tags, explicit=("skill-0000",), count=proxy)
    if counted != warm or not warm.selected or warm.spent > budget:
        raise RuntimeError("Byte fast path diverged from the generic counting path")
    if sha256(warm.text.encode("utf-8")).hexdigest() != warm.digest:
        raise RuntimeError("Output digest mismatch")
    return {
        "workload": name,
        "matches": sum(
            bool(set(skill.tags).intersection(tags)) for skill in pack.manifest.values()
        ),
        "selected": len(warm.selected),
        "omitted": len(warm.omitted),
        "output_bytes": warm.spent,
        "output_digest": warm.digest,
        "planner": summarize(elapsed),
        "generic_counter_proxy": {
            "calls": proxy.calls,
            "input_bytes": proxy.input_bytes,
        },
    }


def measure(size, budget, repeats):
    with TemporaryDirectory(prefix="skillslice-scale-") as directory:
        root = Path(directory)
        manifest_bytes = generate(root, size)
        result = {"pack_size": size, "manifest_bytes": manifest_bytes}
        start = perf_counter_ns()
        try:
            pack = Pack.load(root)
        except PackError as exc:
            return {**result, "status": "unsupported", "reason": str(exc)}
        result["pack_load_ms"] = round((perf_counter_ns() - start) / 1e6, 4)
        result["status"] = "ok"
        result["workloads"] = [
            measure_plan(pack, name, tags, budget, repeats)
            for name, tags in WORKLOADS.items()
        ]
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int, choices=SIZES, default=SIZES)
    parser.add_argument("--budget", type=int, default=8192)
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    if not 512 <= args.budget <= 32768 or not 2 <= args.repeats <= 100:
        parser.error("use a budget of 512–32768 bytes and 2–100 repeats")
    print(
        json.dumps(
            {
                "method": "Warm local filesystem; pack load separate; each plan reads needed bodies again. "
                "Generic counter proxy counts bytes of full rendered inputs, not provider tokens.",
                "budget_bytes": args.budget,
                "planner_repeats": args.repeats,
                "packs": [
                    measure(size, args.budget, args.repeats) for size in args.sizes
                ],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
