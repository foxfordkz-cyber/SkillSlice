"""Paired, deterministic evaluation using a local Transformers snapshot."""

import argparse
import json
import re
import statistics
import time
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path

from skillslice.cli import BACKEND
from skillslice.core import Pack, plan

MODES = ("none", "full_pack", "selected_profile")
SYSTEM = (
    "You are reviewing a fictional Python backend change. "
    "Answer in concise actionable bullets, at most 100 words. "
    "When project policies are supplied, apply them. Do not invent project rules."
)


def fixture_rows(path):
    raw = path.read_bytes()
    rows = json.loads(raw)
    if not isinstance(rows, list) or not 1 <= len(rows) <= 50:
        raise ValueError("Expected 1–50 trusted fixture tasks")
    unique = set()
    for row in rows:
        if set(row) != {"id", "profile", "prompt", "checks"} or row["id"] in unique:
            raise ValueError("Invalid or repeated fixture task")
        unique.add(row["id"])
        if not row["checks"]:
            raise ValueError("Missing rubric")
        for check in row["checks"]:
            re.compile(check["pattern"])
    return rows, sha256(raw).hexdigest()


def grade(text, checks):
    return {c["label"]: bool(re.search(c["pattern"], text)) for c in checks}


def run(args):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    rows, fixture_hash = fixture_rows(args.fixture)
    pack = Pack.load(BACKEND)
    all_text = plan(pack, 1_000_000, explicit=tuple(sorted(pack.manifest))).text
    profile_text = {
        row["profile"]: plan(
            pack, 1_000_000, explicit=pack.resolve_profile(row["profile"])
        ).text
        for row in rows
    }
    torch.set_num_threads(args.threads)
    torch.manual_seed(0)
    tokenizer = AutoTokenizer.from_pretrained(
        str(args.model_dir), trust_remote_code=False, local_files_only=True
    )
    model = AutoModelForCausalLM.from_pretrained(
        str(args.model_dir),
        trust_remote_code=False,
        local_files_only=True,
        use_safetensors=True,
        torch_dtype=torch.float32,
    ).eval()

    def generate(question, context, max_new):
        user = (
            question
            if not context
            else f"Project policy:\n{context}\nTask:\n{question}"
        )
        prompt = tokenizer.apply_chat_template(
            [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}],
            tokenize=False,
            add_generation_prompt=True,
        )
        batch = tokenizer(prompt, add_special_tokens=False, return_tensors="pt")
        tokens_in = batch["input_ids"].shape[1]
        if tokens_in + max_new > model.config.max_position_embeddings:
            raise ValueError("Model window too short; do not silently truncate a mode")
        start = time.perf_counter_ns()
        with torch.inference_mode():
            sequence = model.generate(
                **batch,
                do_sample=False,
                use_cache=True,
                max_new_tokens=max_new,
                pad_token_id=tokenizer.pad_token_id or tokenizer.eos_token_id,
                temperature=None,
                top_p=None,
                top_k=None,
            )[0, tokens_in:]
        elapsed = (time.perf_counter_ns() - start) / 1e6
        return (
            tokenizer.decode(sequence, skip_special_tokens=True),
            tokens_in,
            len(sequence),
            round(elapsed, 2),
        )

    generate("Warm-up only: reply with OK.", "", 4)
    records = []
    for i, row in enumerate(rows[: args.limit]):
        order = MODES[i % 3 :] + MODES[: i % 3]
        pool = {
            "none": "",
            "full_pack": all_text,
            "selected_profile": profile_text[row["profile"]],
        }
        for mode in order:
            text, tok_in, tok_out, elapsed = generate(
                row["prompt"], pool[mode], args.max_new_tokens
            )
            hits = grade(text, row["checks"])
            records.append(
                {
                    "case": row["id"],
                    "profile": row["profile"],
                    "mode": mode,
                    "checks": hits,
                    "passed_all": all(hits.values()),
                    "input_tokens": tok_in,
                    "generated_tokens_including_eos": tok_out,
                    "generate_time_ms": elapsed,
                    "answer": text,
                }
            )
            print(
                f"{row['id']} {mode} {sum(hits.values())}/{len(hits)} {elapsed:.0f}ms",
                flush=True,
            )
    summary = {}
    for mode in MODES:
        cases = [r for r in records if r["mode"] == mode]
        summary[mode] = {
            "all_checks_passed": sum(r["passed_all"] for r in cases),
            "tasks": len(cases),
            "binary_checks_passed": sum(sum(r["checks"].values()) for r in cases),
            "binary_checks": sum(len(r["checks"]) for r in cases),
            "median_input_tokens": statistics.median(r["input_tokens"] for r in cases),
            "median_output_tokens": statistics.median(
                r["generated_tokens_including_eos"] for r in cases
            ),
            "median_generate_ms": statistics.median(
                r["generate_time_ms"] for r in cases
            ),
        }
    return {
        "model_id": args.model_id,
        "revision": args.revision,
        "fixture_sha256": fixture_hash,
        "torch": version("torch"),
        "transformers": version("transformers"),
        "threads": args.threads,
        "greedy": True,
        "max_new_tokens": args.max_new_tokens,
        "complete_fixture": len(rows) == args.limit,
        "summary": summary,
        "rows": records,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", required=True, type=Path)
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument(
        "--fixture", type=Path, default=Path(__file__).with_name("backend_tasks.json")
    )
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--max-new-tokens", type=int, default=120)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--limit", type=int, default=15)
    args = parser.parse_args()
    if min(args.limit, args.threads, args.max_new_tokens) < 1:
        parser.error("Limit, thread count and generation budget must be positive")
    result = run(args)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
