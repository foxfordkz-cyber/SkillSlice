"""Build a standalone portable SKILL.md from an approved profile."""

import json
import re
from pathlib import Path

from .core import MAX_FILE, PackError, _read, byte_count, plan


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
        with path.open("xb") as handle:
            handle.write(output.encode("utf-8"))
    except FileExistsError as exc:
        raise PackError(
            "SKILL.md already exists; export will not overwrite it"
        ) from exc
    except OSError as exc:
        raise PackError("Cannot create SKILL.md in the requested directory") from exc


def is_current_skill(path: Path, name: str, output: str) -> bool:
    if path.name != "SKILL.md" or path.parent.name != name:
        raise PackError(f"Expected a SKILL.md in a directory named {name}")
    return _read(path) == output
