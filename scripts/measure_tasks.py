"""Count the text an agent loads for ten tasks, with and without slicing.

    python scripts/measure_tasks.py            print the table
    python scripts/measure_tasks.py --check    fail if the committed table differs
    python scripts/measure_tasks.py --update   write the table into the document

No model and no network. The method and its limits are in
examples/parcel-team/MEASUREMENT.md, around the table that this script writes.
"""

import argparse
import json
import sys
from pathlib import Path
from statistics import median

from skillslice.core import Pack, PackError, render
from skillslice.measure import counter
from skillslice.verify_suite import verify_suite

TEAM = Path(__file__).resolve().parents[1] / "examples" / "parcel-team"
DOCUMENT = TEAM / "MEASUREMENT.md"
BEGIN, END = "<!-- table: begin -->\n", "<!-- table: end -->\n"


def cards(pack, names):
    """The text of the cards and of every card they require."""
    names = pack.closure(tuple(names))
    return render(names, {name: pack.body(name) for name in names})


def measure(count):
    pack = Pack.load(TEAM / "rules")
    inventory = TEAM / "skillslice.verify.json"
    if not verify_suite(pack, inventory)["ok"]:
        raise PackError(f"the skills are stale. Fix: run verify-suite {inventory}")
    skills = {
        row["profile"]: (TEAM / row["file"]).read_text(encoding="utf-8")
        for row in json.loads(inventory.read_text(encoding="utf-8"))["exports"]
    }
    # A client shows the name and the description of every skill all the time.
    listing = "".join(text.split("---\n")[1] for text in skills.values())
    one_file = count(cards(pack, sorted(pack.manifest)))
    rows = []
    for row in json.loads((TEAM / "tasks.json").read_text(encoding="utf-8")):
        loaded = {
            card
            for name in row["skills"]
            for card in pack.closure(pack.resolve_profile(name))
        }
        missing = set(pack.closure(tuple(row["needs"]))) - loaded
        if missing:
            raise PackError(
                f"{row['task']!r} needs {sorted(missing)}, its skills do not have"
                " them. Fix: correct tasks.json or the profile"
            )
        sliced = count(listing) + sum(count(skills[name]) for name in row["skills"])
        by_hand = count(cards(pack, row["needs"]))
        rows.append((row["task"], row["skills"], sliced, by_hand))
    return {
        "one_file": one_file,
        "listing": count(listing),
        "skills": len(skills),
        "all_skills": count(listing) + sum(map(count, skills.values())),
        "rows": rows,
    }


def less(part, whole):
    return f"{round(100 * (1 - part / whole))}%"


def headline(result, unit):
    sizes = [sliced for _, _, sliced, _ in result["rows"]]
    whole = result["one_file"]
    return (
        f"All rules in one file: {whole:,} {unit} for every task. With skills:"
        f" {min(sizes):,} to {max(sizes):,}, median {round(median(sizes)):,}"
        f" ({less(median(sizes), whole)} less)."
    )


def table(result, unit):
    whole = result["one_file"]
    lines = [
        headline(result, unit),
        "",
        "| Task | Skills it loads | One file | With skills | Less | Cards by hand |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for task, names, sliced, by_hand in result["rows"]:
        lines.append(
            f"| {task} | {', '.join(names) or 'none'} | {whole:,} | {sliced:,}"
            f" | {less(sliced, whole)} | {by_hand:,} |"
        )
    listing, everything = result["listing"], result["all_skills"]
    lines += [
        "",
        f"Names and descriptions of all skills, present in every task: {listing:,} {unit}.",
        f"A session that loads all {result['skills']} skills: {everything:,} {unit},"
        + f" {everything / whole:.1f} times the one file.",
    ]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    action = parser.add_mutually_exclusive_group()
    action.add_argument(
        "--check", action="store_true", help="Compare with the document"
    )
    action.add_argument("--update", action="store_true", help="Rewrite the document")
    action.add_argument("--tokenizer", type=Path, help="Count with this tokenizer.json")
    args = parser.parse_args()
    try:
        count, unit = counter(args.tokenizer)
        text = table(measure(count), "bytes" if unit == "utf8_bytes" else "tokens")
    except PackError as exc:
        print(f"measure_tasks: {exc}", file=sys.stderr)
        return 2
    if not (args.check or args.update):
        sys.stdout.buffer.write(text.encode("utf-8"))
        return 0
    document = DOCUMENT.read_text(encoding="utf-8")
    before, _, rest = document.partition(BEGIN)
    committed, _, after = rest.partition(END)
    if args.update:
        DOCUMENT.write_text(
            before + BEGIN + text + END + after, encoding="utf-8", newline="\n"
        )
    elif committed != text:
        print(
            f"{DOCUMENT.name}: the table differs from the count."
            " Fix: run python scripts/measure_tasks.py --update",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
