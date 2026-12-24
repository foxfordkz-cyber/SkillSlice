"""Count the text of a public skill set: one file, as published, and sliced.

    git clone https://github.com/obra/superpowers
    git -C superpowers checkout 522986dabe61efd8bee711a6ffe30df679cf6195
    python scripts/measure_public_skills.py superpowers

Reads the SKILL.md files as text and runs nothing from that repository. The
method and its limits are in docs/PUBLIC_SKILLS.md.
"""

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from statistics import median

from skillslice.core import (
    MAX_FILE,
    PLAN_LIMIT,
    Pack,
    PackError,
    byte_count,
    render,
)
from skillslice.native_export import build_native

COMMIT = "522986dabe61efd8bee711a6ffe30df679cf6195"
SKILL = re.compile(r"---\n(.*?)\n---\n(.*)", re.DOTALL)
NAMED = re.compile(r"superpowers:([a-z0-9-]+)")


def read_skills(folder):
    """Return {name: (published text, description, body, required names)}."""
    skills = {}
    for path in sorted(folder.glob("*/SKILL.md")):
        # Git on Windows may check the files out with CRLF.
        text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        header, body = SKILL.fullmatch(text).groups()
        description = re.search(r"^description: *(.+)$", header, re.MULTILINE)[1]
        needs = {
            name
            for line in text.split("\n")
            if "REQUIRED" in line
            for name in NAMED.findall(line)
        }
        skills[path.parent.name] = text, description.strip("\"'"), body, sorted(needs)
    return skills


def write_pack(folder, skills):
    """One card and one profile for each published skill."""
    cards = [
        {"id": name, "tags": [], "requires": needs}
        for name, (_, _, _, needs) in skills.items()
    ]
    profiles = {
        name: {"skills": [name], "description": description}
        for name, (_, description, _, _) in skills.items()
    }
    for name, (_, _, body, _) in skills.items():
        (folder / f"{name}.md").write_text(body, encoding="utf-8", newline="\n")
    for name, data in (("pack.json", cards), ("profiles.json", profiles)):
        (folder / name).write_text(json.dumps(data), encoding="utf-8")
    return Pack.load(folder)


def measure(folder):
    skills = read_skills(folder)
    if not skills:
        raise PackError(f"{folder}: no */SKILL.md here. Fix: pass the checkout")
    listing = sum(byte_count(f"{n}: {row[1]}\n") for n, row in skills.items())
    with tempfile.TemporaryDirectory() as temp:
        pack = write_pack(Path(temp), skills)
        names = pack.closure(tuple(skills))
        whole = byte_count(render(names, {n: pack.body(n) for n in names}))
        rows = []
        for name, (text, _, _, _) in skills.items():
            try:
                size, built = byte_count(build_native(pack, name, PLAN_LIMIT)[1]), True
            except PackError as exc:
                refused = re.search(r"needs (\d+) bytes as one SKILL.md", str(exc))
                if not refused:
                    raise
                size, built = int(refused[1]), False
            cards = len(pack.closure((name,)))
            rows.append((name, cards, byte_count(text), size, built))
    return listing, whole, rows


def report(listing, whole, rows):
    built = [row for row in rows if row[4]]
    published = median(listing + row[2] for row in built)
    sliced = median(listing + row[3] for row in built)

    def less(part):
        return f"{100 * (1 - part / whole):.0f}% less"

    lines = [
        "| Skill | Cards with everything required | Published SKILL.md | Built by SkillSlice |",
        "|---|---:|---:|---:|",
    ]
    for name, count, text, size, fits in rows:
        note = "" if fits else f", refused: over {MAX_FILE:,}"
        lines.append(f"| {name} | {count} | {text:,} | {size:,}{note} |")
    lines += [
        "",
        f"All {len(rows)} skills in one file: {whole:,} bytes.",
        f"Names and descriptions, present in every session: {listing:,} bytes.",
        f"One skill and the descriptions, median of the {len(built)} that were built:",
        f"- as published: {published:,.0f} bytes ({less(published)} than the one file)",
        f"- built by SkillSlice: {sliced:,.0f} bytes ({less(sliced)} than the one file)",
    ]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("checkout", type=Path, help="Clone of obra/superpowers")
    checkout = parser.parse_args().checkout
    head = subprocess.run(
        ["git", "-C", str(checkout), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    if head != COMMIT:
        print(
            f"measure_public_skills: {checkout} is not at commit {COMMIT}."
            f" Fix: git -C {checkout} checkout {COMMIT}",
            file=sys.stderr,
        )
        return 2
    try:
        sys.stdout.buffer.write(report(*measure(checkout / "skills")).encode("utf-8"))
    except PackError as exc:
        print(f"measure_public_skills: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
