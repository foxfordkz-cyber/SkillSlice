"""Read-only release check for an explicit project-relative export inventory."""

import re
from pathlib import Path

from .core import MAX_FILE, JsonFile, byte_count, is_link, quoted, valid
from .locate import closest
from .native_export import build_native, drift_note, read_export

PATH_COMPONENT = re.compile(r"[A-Za-z0-9_.-]{1,64}")
HEADING = re.compile(r"^## ([a-z0-9][a-z0-9-]{0,47})[ \t\r]*$", re.MULTILINE)
EXAMPLE = (
    '{"version": 1, "exports": [{"profile": "api-contract",'
    ' "file": "skillslice-api-contract/SKILL.md", "budget": 2800}]}'
)


def entry_path(root: Path, value: str, fail) -> Path:
    """Resolve an inventory path; fail(problem, fix) builds the error."""
    parts = value.split("/") if isinstance(value, str) else [""]
    if len(parts) > 12 or any(
        not PATH_COMPONENT.fullmatch(part) or part in {".", ".."} for part in parts
    ):
        raise fail(
            f"invalid path {quoted(value)}",
            "write a path relative to this file, with forward slashes"
            " and without .. or a drive letter",
        )
    target = root
    for part in parts:
        target = target / part
        if is_link(target):
            raise fail(
                f'"{part}" in this path is a symlink or a junction',
                "use a regular directory",
            )
    return target


def verify_suite(pack, manifest: Path, notes: list | None = None):
    """Compare every listed export with a fresh build.

    notes, when given, receives one sentence for each export that is not current.
    """
    inventory = JsonFile(
        manifest,
        public="Invalid verification inventory",
        missing=f"pass the path of an inventory, for example {EXAMPLE}",
    )
    document = inventory.data
    fields = ("version", "exports")
    inventory.check_fields((), document, fields, fields, "the inventory")
    if type(document["version"]) is not int or document["version"] != 1:
        raise inventory.error(
            ("version",), "unknown inventory version", 'write "version": 1'
        )
    exports = document["exports"]
    if not isinstance(exports, list) or not 1 <= len(exports) <= 64:
        raise inventory.error(
            ("exports",), "expected a list of 1-64 exports", f"write {EXAMPLE}"
        )
    root = manifest.absolute().parent.resolve()
    checks = []
    seen = {}
    for index, entry in enumerate(exports):
        fields = ("profile", "file", "budget")
        inventory.check_fields(
            ("exports", index), entry, fields, fields, f"export {index + 1}"
        )

        def fail(key, problem, fix, index=index):
            return inventory.error(("exports", index, key), problem, fix)

        profile, relative, budget = entry["profile"], entry["file"], entry["budget"]
        if not valid(profile) or profile not in pack.profiles:
            raise fail(
                "profile",
                f"no profile {quoted(profile)} in the pack being checked",
                f"{closest(profile, pack.profiles)} If the name is right,"
                " choose its pack with --pack or --bundled",
            )
        if type(budget) is not int or not 1 <= budget <= MAX_FILE:
            raise fail(
                "budget",
                f"invalid budget {quoted(budget)}",
                f"write a whole number of UTF-8 bytes from 1 to {MAX_FILE}",
            )
        file = entry_path(
            root, relative, lambda problem, fix, fail=fail: fail("file", problem, fix)
        )
        canonical = str(file).casefold()
        if canonical in seen:
            raise fail(
                "file",
                f"{quoted(relative)} is already listed as export {seen[canonical]}",
                "delete one of them",
            )
        seen[canonical] = index + 1
        # The largest allowed budget here, so that a small one is reported at
        # its own line in the inventory.
        name, expected = build_native(pack, profile, MAX_FILE)
        size = byte_count(expected)
        if size > budget:
            raise fail(
                "budget",
                f'"{profile}" needs {size} bytes as a complete SKILL.md,'
                f" the budget is {budget}",
                f"raise it to at least {size}, or list fewer cards in the profile",
            )
        if file.name != "SKILL.md" or file.parent.name != name:
            raise fail(
                "file",
                f"{quoted(relative)} does not end in {name}/SKILL.md",
                f"name the directory {name} and the file SKILL.md",
            )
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
        if status != "current" and notes is not None:
            notes.append(drift_note(pack, file, expected, profile, budget))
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
