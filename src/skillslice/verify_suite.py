"""Read-only release check for an explicit project-relative export inventory."""

import json
import re
from pathlib import Path

from .core import PackError, _read, valid
from .native_export import build_native, read_export

PATH_COMPONENT = re.compile(r"[A-Za-z0-9_.-]{1,64}")
HEADING = re.compile(r"^## ([a-z0-9][a-z0-9-]{0,47})[ \t]*$", re.MULTILINE)


def entry_path(root: Path, value: str) -> Path:
    if not isinstance(value, str) or len(value) > 512:
        raise PackError("Invalid inventory path")
    parts = value.split("/")
    if len(parts) > 12 or any(
        not PATH_COMPONENT.fullmatch(part) or part in {".", ".."} for part in parts
    ):
        raise PackError(
            "Inventory paths must be relative, without traversal or drive letters"
        )
    target = root
    for part in parts:
        target = target / part
        if target.is_symlink():
            raise PackError("Symlinks are not allowed in inventory paths")
    return target


def verify_suite(pack, manifest: Path):
    raw = _read(manifest)
    try:
        document = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise PackError("Invalid verification inventory JSON") from exc
    if (
        not isinstance(document, dict)
        or set(document) != {"version", "exports"}
        or type(document["version"]) is not int
        or document["version"] != 1
        or not isinstance(document["exports"], list)
        or not 1 <= len(document["exports"]) <= 64
    ):
        raise PackError("Expected inventory version 1 and 1–64 exports")
    root = manifest.absolute().parent.resolve()
    checks = []
    seen = set()
    for entry in document["exports"]:
        if not isinstance(entry, dict) or set(entry) != {"profile", "file", "budget"}:
            raise PackError("Every export needs profile, file and budget")
        profile, relative, budget = entry["profile"], entry["file"], entry["budget"]
        if not valid(profile) or type(budget) is not int or not 1 <= budget <= 32768:
            raise PackError("Expected a profile ID and a UTF-8 budget of 1–32768")
        file = entry_path(root, relative)
        canonical = str(file).casefold()
        if canonical in seen:
            raise PackError("An export file must not be listed twice")
        seen.add(canonical)
        name, expected = build_native(pack, profile, budget)
        if file.name != "SKILL.md" or file.parent.name != name:
            raise PackError(f"Expected SKILL.md in a directory named {name}")
        planned = pack.closure(pack.resolve_profile(profile))
        actual = read_export(file)
        if actual is None:
            status, missing = "missing", planned
        else:
            # Undecodable or oversized bytes are drift of the artifact (exit 1).
            text = actual.decode("utf-8", errors="replace")
            actual_ids = set(HEADING.findall(text))
            status = "current" if actual == expected.encode("utf-8") else "stale"
            missing = tuple(x for x in planned if x not in actual_ids)
        checks.append(
            {
                "file": relative,
                "profile": profile,
                "status": status,
                "missing_sections": missing,
            }
        )
    return {
        "ok": all(x["status"] == "current" for x in checks),
        "checked": len(checks),
        "exports": checks,
    }
