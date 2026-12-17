"""Generate client configuration without reading or changing client state."""

import json
import sys
from collections.abc import Sequence
from pathlib import Path

CLIENTS = ("codex", "claude", "gemini", "cursor", "vscode")


def launch_argv(pack: Path | None = None, tokenizer: Path | None = None) -> list[str]:
    # Do not resolve the Python executable: a venv's executable can be a symlink,
    # and resolving it may switch to the base Python without this installation.
    args = [str(Path(sys.executable).absolute()), "-I", "-m", "skillslice.cli"]
    if pack is not None:
        args.extend(("--pack", str(pack.absolute())))
    args.append("serve")
    if tokenizer is not None:
        args.extend(("--tokenizer", str(tokenizer.absolute())))
    return args


def config_for(client: str, argv: Sequence[str]) -> str:
    command, *args = argv
    if client == "codex":
        return (
            "[mcp_servers.skillslice]\n"
            f"command = {json.dumps(command, ensure_ascii=False)}\n"
            f"args = {json.dumps(args, ensure_ascii=False)}\n"
        )
    if client not in CLIENTS:
        raise ValueError("Unknown MCP client")
    entry: dict = {"command": command, "args": args}
    if client in {"vscode", "claude"}:
        entry["type"] = "stdio"
    root = "servers" if client == "vscode" else "mcpServers"
    return (
        json.dumps({root: {"skillslice": entry}}, ensure_ascii=False, indent=2) + "\n"
    )
