"""Probe the exact local launcher used by the generated MCP config."""

import os
from collections.abc import Sequence
from datetime import timedelta

from anyio import fail_after, run
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from .core import Pack, PackError, plan


def doctor(argv: Sequence[str], pack: Pack, count, unit: str) -> dict:
    expected = plan(pack, 32768, explicit=(next(iter(pack.manifest)),), count=count)
    if len(expected.text.encode("utf-8")) > 32768:
        raise PackError("Use a smaller first skill for the self-test")
    spec = StdioServerParameters(command=argv[0], args=list(argv[1:]), env={})
    # Keep the child stdout for protocol only. Never write logs containing
    # paths or environment details into the diagnostics report.
    with open(os.devnull, "w", encoding="utf-8") as suppressed:

        async def probe():
            stage = "launch"
            try:
                with fail_after(12):
                    async with (
                        stdio_client(spec, errlog=suppressed) as (read, write),
                        ClientSession(read, write, timedelta(seconds=5)) as client,
                    ):
                        stage = "initialize"
                        welcome = await client.initialize()
                        stage = "list_tools"
                        registry = await client.list_tools()
                        if welcome.serverInfo.name != "SkillSlice" or [
                            t.name for t in registry.tools
                        ] != ["load_context"]:
                            raise PackError("Unexpected MCP server or tool registry")
                        stage = "tool_call"
                        call = await client.call_tool(
                            "load_context",
                            {"skills": [next(iter(pack.manifest))], "budget": 32768},
                        )
                        if (
                            call.isError
                            or len(call.content) != 1
                            or getattr(call.content[0], "text", None) != expected.text
                        ):
                            raise PackError("MCP output did not match the local pack")
                        return {
                            "ok": True,
                            "protocol": welcome.protocolVersion,
                            "checks": ["initialize", "list_tools", "tool_call"],
                            "budget_unit": unit,
                        }
            except Exception as exc:
                # The failing phase is actionable without echoing child output.
                raise PackError(
                    f"MCP self-test failed at {stage}; check the package installation"
                ) from exc

        return run(probe)
