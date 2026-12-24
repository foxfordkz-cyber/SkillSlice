"""CLI for composing ready-to-inspect software skill context."""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from . import __version__
from .core import PLAN_LIMIT, Pack, PackError, plan, render
from .explain import explain_profile
from .measure import counter
from .native_export import (
    build_native,
    drift_note,
    link_notes,
    skill_status,
    write_new_skill,
)
from .project_guide import GUIDE_FILES, guide_for, write_new_guide
from .routing import assess
from .setup_config import CLIENTS, config_for, launch_argv
from .verify_suite import verify_suite

DEFAULT = Path(__file__).with_name("pack")
BACKEND = Path(__file__).with_name("backend_pack")


def add_source(parser, default):
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--pack",
        type=Path,
        default=default,
        help="Directory of your own rules (contains pack.json)",
    )
    source.add_argument(
        "--bundled",
        choices=("backend", "extended"),
        default=default,
        help="Example rules shipped with the tool (default: backend)",
    )


def main(argv=None):
    parser = argparse.ArgumentParser(prog="skillslice", description=__doc__)
    parser.add_argument(
        "--version", action="version", version=f"skillslice {__version__}"
    )
    add_source(parser, None)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="List IDs and tags without reading their prompts")
    route = commands.add_parser(
        "suggest", help="Suggest a profile without loading skill text"
    )
    route.add_argument("query")
    commands.add_parser("profiles", help="List profiles with required skill IDs")
    commands.add_parser(
        "audit",
        help="Check all cards, their dependencies and that each profile can be exported",
    )
    serve = commands.add_parser("serve", help="Run a local MCP server over stdio")
    serve.add_argument("--tokenizer", type=Path, help="Optional local tokenizer.json")
    setup = commands.add_parser(
        "setup", help="Print a client config without editing files"
    )
    setup.add_argument("client", choices=CLIENTS)
    for sub in (
        setup,
        commands.add_parser("doctor", help="Probe the installed MCP launcher"),
    ):
        sub.add_argument("--tokenizer", type=Path, help="Optional local tokenizer.json")
    export = commands.add_parser("export", help="Compile a standalone Agent Skill")
    export.add_argument("--profile", required=True)
    export.add_argument("--budget", type=int, required=True)
    export.add_argument("--tokenizer", type=Path, help="Optional local tokenizer.json")
    export.add_argument(
        "--output", type=Path, help="Create a new SKILL.md without overwriting"
    )
    verify = commands.add_parser(
        "verify-native", help="Detect stale exported SKILL.md files"
    )
    verify.add_argument("--profile", required=True)
    verify.add_argument("--budget", type=int, required=True)
    verify.add_argument("--tokenizer", type=Path, help="Optional local tokenizer.json")
    verify.add_argument("file", type=Path)
    explain = commands.add_parser(
        "explain", help="Show profile dependencies and exact size needed"
    )
    explain.add_argument("--profile", required=True)
    explain.add_argument("--budget", type=int, required=True)
    explain.add_argument(
        "--native", action="store_true", help="Measure the complete SKILL.md"
    )
    explain.add_argument("--tokenizer", type=Path, help="Optional local tokenizer.json")
    suite = commands.add_parser(
        "verify-suite", help="Check all exports in a local inventory"
    )
    suite.add_argument("inventory", type=Path)
    guide = commands.add_parser("guide", help="Print a short repo instruction file")
    guide.add_argument("client", choices=tuple(GUIDE_FILES))
    guide.add_argument("--output", type=Path, help="Create a guide only at a new path")
    for command, summary in (
        ("plan", "Show which cards a selection needs and their size, without text"),
        ("render", "Print the text of the selected cards"),
        ("compare", "Compare a selection with the size of the whole pack"),
    ):
        sub = commands.add_parser(command, help=summary)
        sub.add_argument("--tag", action="append", default=[], help="Add by tag")
        sub.add_argument("--skill", action="append", default=[], help="Add by card ID")
        sub.add_argument("--profile", help="An all-or-nothing reusable workflow")
        sub.add_argument(
            "--budget", type=int, required=True, help="Largest size, in UTF-8 bytes"
        )
        sub.add_argument("--tokenizer", type=Path, help="Optional local tokenizer.json")
    for sub in commands.choices.values():
        # Also accepted after the command, where most people type it first.
        # SUPPRESS keeps a value that was given before the command.
        add_source(sub, argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.pack and args.bundled:
        parser.error("argument --bundled: not allowed with argument --pack")
    try:
        if args.command == "guide":
            name, output = guide_for(args.client)
            if args.output is not None:
                write_new_guide(args.output, name, output)
            else:
                sys.stdout.buffer.write(output.encode("utf-8"))
            return 0
        root = args.pack or (DEFAULT if args.bundled == "extended" else BACKEND)
        pack = Pack.load(root)
        if args.command == "explain":
            count, unit = counter(args.tokenizer)
            report = explain_profile(
                pack, args.profile, args.budget, count, unit, native=args.native
            )
            print(json.dumps(report, indent=2))
            return 0 if report["fits"] else 1
        if args.command == "verify-suite":
            notes: list[str] = []
            report = verify_suite(pack, args.inventory, notes)
            print(json.dumps(report, indent=2))
            for note in notes:
                print(f"skillslice: {note}", file=sys.stderr)
            return 0 if report["ok"] else 1
        if args.command == "verify-native":
            count, unit = counter(args.tokenizer)
            name, output = build_native(pack, args.profile, args.budget, count)
            status = skill_status(args.file, name, output)
            matches = status == "current"
            print(
                json.dumps(
                    {
                        "profile": args.profile,
                        "ok": matches,
                        "status": status,
                        "budget_unit": unit,
                    }
                )
            )
            if not matches:
                note = drift_note(pack, args.file, output, args.profile, args.budget)
                print(f"skillslice: {note}", file=sys.stderr)
            return 0 if matches else 1
        if args.command == "export":
            count, _ = counter(args.tokenizer)
            name, output = build_native(pack, args.profile, args.budget, count)
            if args.output is not None:
                write_new_skill(args.output, name, output)
            else:
                sys.stdout.buffer.write(output.encode("utf-8"))
            return 0
        if args.command in {"setup", "doctor"}:
            source = pack.root if pack.root != BACKEND.resolve() else None
            argv = launch_argv(source, args.tokenizer)
            if args.command == "setup":
                sys.stdout.buffer.write(config_for(args.client, argv).encode("utf-8"))
                return 0
            try:
                from .doctor import doctor
            except ImportError as exc:
                raise PackError("Install skillslice[mcp] to run the self-test") from exc
            count, unit = counter(args.tokenizer)
            print(json.dumps(doctor(argv, pack, count, unit)))
            return 0
        if args.command == "serve":
            try:
                from .mcp_server import serve
            except ImportError as exc:
                raise PackError("Install skillslice[mcp] to enable the server") from exc
            count, unit = counter(args.tokenizer)
            serve(pack, count, unit)
            return 0
        if args.command == "list":
            data = [asdict(pack.manifest[k]) for k in sorted(pack.manifest)]
        elif args.command == "suggest":
            route = assess(args.query, pack)
            data = {**asdict(route), "loaded": False}
        elif args.command == "profiles":
            data = pack.profiles
        elif args.command == "audit":
            for name in pack.manifest:
                for note in link_notes(pack, name, pack.body(name)):
                    print(f"skillslice: {note}", file=sys.stderr)
            for name in pack.profiles:
                build_native(pack, name, PLAN_LIMIT)
            data = {
                "skills_checked": len(pack.manifest),
                "profiles_checked": len(pack.profiles),
                "ok": True,
            }
        else:
            if not (args.tag or args.skill or args.profile):
                raise PackError(
                    "nothing is selected. Fix: add --profile, --skill or --tag"
                )
            count, unit = counter(args.tokenizer)
            required = (
                pack.resolve_profile(args.profile) if args.profile is not None else ()
            )
            result = plan(pack, args.budget, args.tag, (*required, *args.skill), count)
            if args.command == "render":
                if not result.selected:
                    raise PackError(
                        f"no card fits the budget {args.budget}. Fix: raise --budget;"
                        " plan with the same arguments lists what was left out"
                    )
                # Count, digest and output refer to exactly the same UTF-8 bytes.
                sys.stdout.buffer.write(result.text.encode("utf-8"))
                return 0
            data = asdict(result)
            del data["text"]
            data["unit"] = unit
            if args.command == "compare":
                names = pack.closure(tuple(sorted(pack.manifest)))
                size = count(render(names, {name: pack.body(name) for name in names}))
                data["load_all"] = size
                data["saved_vs_load_all"] = size - result.spent
        print(json.dumps(data, ensure_ascii=True, indent=2))
        return 0
    except PackError as exc:
        print(f"skillslice: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
