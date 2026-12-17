"""Tokenize observed MCP payloads, not a vendor API or a billing estimate."""

import json
import os
import sys
from argparse import ArgumentParser
from datetime import timedelta
from importlib.metadata import version
from statistics import median

from anyio import fail_after, run
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from tiktoken import get_encoding

from skillslice.cli import DEFAULT
from skillslice.core import Pack, render

SCENARIOS = (
    ("api-tests", {"tags": ["api", "quality"], "budget": 1100}, ("api", "tests")),
    ("database", {"skills": ["postgres"], "budget": 2000}, ("postgres",)),
    ("privacy", {"skills": ["privacy"], "budget": 1400}, ("privacy",)),
    (
        "production-release",
        {"skills": ["release", "observability"], "budget": 2400},
        ("release", "observability"),
    ),
    (
        "defensive-authorization",
        {"skills": ["secure-authorization"], "budget": 1800},
        ("secure-authorization",),
    ),
    (
        "contract-research",
        {"skills": ["legal-contracts"], "budget": 1300},
        ("legal-contracts",),
    ),
    (
        "medical-fixtures",
        {"skills": ["health-synthetic"], "budget": 2100},
        ("health-synthetic",),
    ),
    (
        "kazakh-writing",
        {"skills": ["write-natural-kk"], "budget": 1800},
        ("write-natural-kk",),
    ),
    ("documentation", {"skills": ["docs"], "budget": 1000}, ("docs",)),
)


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def render_pack(pack, seeds):
    names = pack.closure(seeds)
    return render(names, {name: pack.body(name) for name in names})


async def measure(names):
    encoders = {name: get_encoding(name) for name in names}
    pack = Pack.load(DEFAULT)
    all_cards = render_pack(pack, tuple(sorted(pack.manifest)))
    env = {"PYTHONPATH": os.environ["PYTHONPATH"]} if "PYTHONPATH" in os.environ else {}
    spec = StdioServerParameters(
        command=sys.executable,
        args=["-m", "skillslice.cli", "--bundled", "extended", "serve"],
        env=env,
    )
    report = {"tiktoken_version": version("tiktoken"), "encodings": {}}
    with fail_after(30):
        async with (
            stdio_client(spec) as (read, write),
            ClientSession(read, write, timedelta(seconds=5)) as client,
        ):
            await client.initialize()
            schemas = compact(
                [
                    x.model_dump(exclude_none=True)
                    for x in (await client.list_tools()).tools
                ]
            )
            catalog = await client.call_tool("load_context", {"find": "health"})
            catalog_envelope = compact(catalog.model_dump(exclude_none=True))
            rows = []
            for name, params, must_have in SCENARIOS:
                base = await client.call_tool("load_context", params)
                initial_args = {**params, "have": "new"}
                initial = await client.call_tool("load_context", initial_args)
                assert not initial.isError and not base.isError
                marker, content = initial.content[0].text.split("\n\n", 1)
                assert marker.startswith("Digest: ") and base.content[0].text == content
                digest = marker.removeprefix("Digest: ")
                repeat_args = {**params, "have": digest}
                repeat = await client.call_tool("load_context", repeat_args)
                refresh = await client.call_tool("load_context", params)
                assert repeat.content[0].text == "Unchanged; reuse existing context."
                assert not refresh.isError and refresh.content[0].text == content
                assert all(
                    f"## {skill}\n" in content for skill in pack.closure(must_have)
                )
                rows.append(
                    (
                        name,
                        params,
                        base,
                        initial_args,
                        initial,
                        repeat_args,
                        repeat,
                        refresh,
                        render_pack(pack, must_have),
                    )
                )
    for name, encoding in encoders.items():

        def count(text, encoder=encoding):
            return len(encoder.encode_ordinary(text))

        all_size = count(all_cards)
        schema_size = count(schemas)
        output = []
        for (
            scenario,
            params,
            base,
            initial_args,
            initial,
            repeat_args,
            repeat,
            refresh,
            manual,
        ) in rows:

            def exchange(args, result, count=count):
                return count(
                    compact({"name": "load_context", "arguments": args})
                ) + count(compact(result.model_dump(exclude_none=True)))

            output.append(
                {
                    "scenario": scenario,
                    "selected_text": count(base.content[0].text),
                    "manual_curated_text": count(manual),
                    "single_call_plus_schema": schema_size + exchange(params, base),
                    "cache_opt_in_initial_exchange": exchange(initial_args, initial),
                    "repeat_reuse_exchange": exchange(repeat_args, repeat),
                    "repeat_reload_exchange": exchange(params, refresh),
                }
            )
        report["encodings"][name] = {
            "load_all_text": all_size,
            "schemas": schema_size,
            "health_catalog_result": count(catalog_envelope),
            "scenarios": output,
            "median_saved_vs_all_including_schema_pct": round(
                median(
                    (1 - row["single_call_plus_schema"] / all_size) * 100
                    for row in output
                ),
                1,
            ),
            "median_saved_repeat_exchange_pct": round(
                median(
                    (1 - row["repeat_reuse_exchange"] / row["repeat_reload_exchange"])
                    * 100
                    for row in output
                ),
                1,
            ),
        }
    return report


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("encodings", nargs="*", default=["o200k_base", "cl100k_base"])
    args = parser.parse_args()
    print(json.dumps(run(measure, args.encodings), indent=2))
