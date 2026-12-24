"""Build a standalone portable SKILL.md from an approved profile."""

import json
import os
import re
from pathlib import Path

from .core import (
    MAX_FILE,
    PLAN_LIMIT,
    byte_count,
    check_budget,
    located,
    plan,
    read_bytes,
    write_new_file,
)
from .locate import shown

# mkdir on Windows creates the parents itself and takes "-p" for a name.
MKDIR = "mkdir" if os.name == "nt" else "mkdir -p"


def build_native(pack, profile, budget, count=byte_count):
    mandatory = pack.resolve_profile(profile)
    name = f"skillslice-{profile}"
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name) or len(name) > 64:
        raise pack.profile_error(
            profile,
            f'"{profile}" cannot be part of a skill directory name',
            "rename the profile: single hyphens only, and not at the end",
            public="Profile ID cannot be an Agent Skills directory name",
        )
    meta = pack.metadata.get(profile)
    description = (
        meta.description if meta else ""
    ) or f"Load the required {profile} workflow cards together."
    # JSON quoted strings are valid YAML scalars and do not interpolate content.
    header = f"---\nname: {name}\ndescription: {json.dumps(description, ensure_ascii=False)}\n---\n\n"
    check_budget(budget)
    # Measure only the delivered document. Token counts are not additive: with
    # some tokenizers the front matter and body together cost fewer tokens than
    # the body alone, so a separate body check would refuse a file that fits.
    rendered = plan(pack, PLAN_LIMIT, explicit=mandatory, count=count)
    output = header + rendered.text
    if byte_count(output) > MAX_FILE:
        raise pack.profile_error(
            profile,
            f'"{profile}" needs {byte_count(output)} bytes as one SKILL.md,'
            f" the limit is {MAX_FILE}",
            "split the profile into two",
            public="Export exceeds the 32 KiB portable-file limit",
        )
    size = count(output)
    if size > budget:
        raise pack.profile_error(
            profile,
            f'"{profile}" needs a budget of {size} for the complete SKILL.md,'
            f" the budget is {budget}",
            f"raise the budget to at least {size}, or list fewer cards in the profile",
            public="SKILL.md including metadata exceeds the budget",
        )
    return name, output


RELATIVE_LINK = re.compile(
    r"\]\(<?(?![a-z][a-z0-9+.-]*:|[#/])([^\s()<>]+)", re.IGNORECASE
)


def link_notes(pack, name: str, body: str):
    """Name every link that works beside the card but not beside SKILL.md."""
    fenced = False
    for number, line in enumerate(body.splitlines(), 1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif not fenced:
            for target in RELATIVE_LINK.findall(line):
                yield (
                    f'{shown(pack.root / name)}.md:{number}: the link "{target}"'
                    " will not work in the skill, because export copies only the text"
                    " of the card. Fix: put the text into the card, or name the file"
                    " by its path from the root of the project, without a link"
                )


def write_new_skill(path: Path, name: str, output: str):
    if path.name != "SKILL.md" or path.parent.name != name:
        raise located(
            path,
            None,
            "the skill must be written to a directory with its own name",
            f"pass --output {Path(name, 'SKILL.md')}",
            public="Unexpected SKILL.md path",
        )
    if not path.parent.is_dir():
        raise located(
            path.parent,
            None,
            "this directory does not exist",
            f'create it first: {MKDIR} "{path.parent}"',
            public="Cannot create SKILL.md in the requested directory",
        )
    try:
        # All bytes or no file: an interrupted write must not leave a truncated skill.
        write_new_file(path, output.encode("utf-8"))
    except FileExistsError as exc:
        raise located(
            path,
            None,
            "this file already exists and export does not overwrite it",
            "compare it with the output of export without --output,"
            " then delete it and run this command again",
            public="SKILL.md already exists; export will not overwrite it",
        ) from exc
    except OSError as exc:
        raise located(
            path,
            None,
            f"cannot create this file ({exc.strerror or type(exc).__name__})",
            "check the directory permissions and free space",
            public="Cannot create SKILL.md in the requested directory",
        ) from exc


def read_export(path: Path):
    """Return an exported file's bytes (at most MAX_FILE + 1), or None if absent.

    Content that is not valid UTF-8 or exceeds the portable limit cannot match
    a fresh build, so callers report it as drift rather than bad configuration.
    """
    if not path.is_symlink() and not path.exists():
        return None
    return read_bytes(path, max_bytes=MAX_FILE)


def skill_status(path: Path, name: str, output: str) -> str:
    if path.name != "SKILL.md" or path.parent.name != name:
        raise located(
            path,
            None,
            f"the profile is exported as {name}/SKILL.md, not to this path",
            f"pass a path that ends in {Path(name, 'SKILL.md')}",
            public="Unexpected SKILL.md path",
        )
    actual = read_export(path)
    if actual is None:
        return "missing"
    return "current" if actual == output.encode("utf-8") else "stale"


def export_command(pack, profile: str, budget: int, path: Path) -> str:
    """The command that builds this export, ready to copy."""
    source = f' --pack "{shown(pack.root)}"'
    if pack.root.parent == Path(__file__).resolve().parent:
        source = "" if pack.root.name == "backend_pack" else " --bundled extended"
    return (
        f"skillslice export{source} --profile {profile} --budget {budget}"
        f' --output "{shown(path)}"'
    )


def drift_note(pack, path: Path, output: str, profile: str, budget: int) -> str:
    """Explain a stale or missing export; the report itself stays plain JSON."""
    actual = read_export(path)
    command = export_command(pack, profile, budget, path)
    if actual is None:
        return f"{shown(path)}: this export is missing. Fix: {command}"
    elif actual.replace(b"\r\n", b"\n") == output.replace("\r\n", "\n").encode():
        return (
            f"{shown(path)}: only the line endings differ from the rules. Fix: add"
            ' "*.md text eol=lf" to .gitattributes, then check the files out again'
        )
    return (
        f"{shown(path)}: this export does not match the rules. Fix: change the rules,"
        f" not this file; then delete this file and run: {command}"
    )


def is_current_skill(path: Path, name: str, output: str) -> bool:
    return skill_status(path, name, output) == "current"
