"""Build a standalone portable SKILL.md from an approved profile."""

import json
import re
from pathlib import Path

from .core import MAX_FILE, PackError, byte_count, plan, read_bytes, write_new_file


def build_native(pack, profile, budget, count=byte_count):
    mandatory = pack.resolve_profile(profile)
    name = f"skillslice-{profile}"
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name) or len(name) > 64:
        raise PackError("Profile ID cannot be an Agent Skills directory name")
    meta = pack.metadata.get(profile)
    description = (
        meta.description if meta else ""
    ) or f"Load the required {profile} workflow cards together."
    # JSON quoted strings are valid YAML scalars and do not interpolate content.
    header = f"---\nname: {name}\ndescription: {json.dumps(description, ensure_ascii=False)}\n---\n\n"
    rendered = plan(pack, budget, explicit=mandatory, count=count)
    output = header + rendered.text
    if byte_count(output) > MAX_FILE:
        raise PackError("Export exceeds the 32 KiB portable-file limit")
    if count(output) > budget:
        raise PackError("SKILL.md including metadata exceeds the budget")
    return name, output


def write_new_skill(path: Path, name: str, output: str):
    if path.name != "SKILL.md" or path.parent.name != name:
        raise PackError(f"Use an existing directory named {name} and a new SKILL.md")
    try:
        # All bytes or no file: an interrupted write must not leave a truncated skill.
        write_new_file(path, output.encode("utf-8"))
    except FileExistsError as exc:
        raise PackError(
            "SKILL.md already exists; export will not overwrite it"
        ) from exc
    except OSError as exc:
        raise PackError("Cannot create SKILL.md in the requested directory") from exc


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
        raise PackError(f"Expected a SKILL.md in a directory named {name}")
    actual = read_export(path)
    if actual is None:
        return "missing"
    return "current" if actual == output.encode("utf-8") else "stale"


def is_current_skill(path: Path, name: str, output: str) -> bool:
    return skill_status(path, name, output) == "current"
