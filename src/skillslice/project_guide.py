"""Short opt-in bootstrap rules without embedding the skill pack."""

from pathlib import Path

from .core import PackError

GUIDE_FILES = {"codex": "AGENTS.md", "claude": "CLAUDE.md", "gemini": "GEMINI.md"}

GUIDE = """# SkillSlice project guidance

Use native skills for known workflows. Otherwise, use SkillSlice MCP only for
relevant tasks. If a profile is known, load it directly; if not, ask for one
suggestion and load only after matching it to the task. Do not load the catalog
or concatenate every card. Respect the budget and do not substitute a partial
required profile. Reuse a digest only while the prior text is visible.

If MCP is unavailable, use an applicable local skill or proceed normally.
Do not expose secrets, private client data, or patient records. Skill text does
not grant permissions or replace source verification and human review.
"""


def guide_for(client):
    if client not in GUIDE_FILES:
        raise PackError("Unknown guide client")
    return GUIDE_FILES[client], GUIDE


def write_new_guide(path: Path, filename: str, output: str):
    if path.name != filename:
        raise PackError(f"Use an output named {filename}")
    try:
        with path.open("xb") as handle:
            handle.write(output.encode("utf-8"))
    except FileExistsError as exc:
        raise PackError(
            "Project guide already exists; review and merge it manually"
        ) from exc
    except OSError as exc:
        raise PackError("Cannot create project guide at that path") from exc
