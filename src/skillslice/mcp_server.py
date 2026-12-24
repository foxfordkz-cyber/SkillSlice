"""Small single-tool stdio surface. The pack is chosen only at server launch."""

import re

from anyio import run
from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from .core import MAX_PACK, Pack, PackError, byte_count, plan, valid
from .routing import assess

MAX_BYTES = 32768
MAX_ARGS = 12
UNCHANGED = "Unchanged; reuse existing context."
SLICE = "load_context"
FIELDS = frozenset({"tags", "skills", "budget", "have", "profile"})
DISCOVERY = frozenset({"find", "page"})
PAGE_SIZE = 8
MAX_PAGES = (MAX_PACK + PAGE_SIZE - 1) // PAGE_SIZE
CATALOG_QUERY = (
    "Use find and optional page (from 1) to browse 8 skill IDs; no args starts page 1."
)


def response(text, *, error=False):
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=text)], isError=error
    )


def handle(pack, count, args):
    if "query" in args:
        if set(args) != {"query"}:
            raise PackError("Query suggestions cannot be combined with loading")
        route = assess(args["query"], pack)
        if route.profile is not None:
            return f"Suggested profile: {route.profile}. No skill text loaded."
        if route.status == "ambiguous" and route.alternatives:
            return (
                "No clear profile. Clarify which workflow: "
                + ", ".join(route.alternatives)
                + "."
            )
        if route.status == "weak":
            return "No clear profile. Give a more specific intended outcome or choose a profile."
        return "No matching profile. You can browse the catalog or name a skill."
    if not args or args.keys() & DISCOVERY:
        if args.keys() - DISCOVERY:
            raise PackError("Catalog lookup cannot be combined with context selection")
        term, page = args.get("find", ""), args.get("page", 1)
        if (
            (term != "" and not valid(term))
            or type(page) is not int
            or not 1 <= page <= MAX_PAGES
        ):
            raise PackError("Use a valid tag or ID prefix and a positive page")
        if term == "profiles":
            entries = {name: pack.profiles[name] for name in sorted(pack.profiles)}
            noun = "profiles"
        else:
            entries = {
                name: skill.tags[:4]
                for name, skill in sorted(pack.manifest.items())
                if not term or name.startswith(term) or term in skill.tags
            }
            noun = "skills"
        pages = (len(entries) + PAGE_SIZE - 1) // PAGE_SIZE
        if not entries:
            return f"No matching {noun}."
        if page > pages:
            raise PackError("Catalog page does not exist")
        selected = tuple(entries)[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]
        lines = [f"{len(entries)} {noun}; page {page}/{pages}"]
        lines.extend(f"{name}: {', '.join(entries[name])}" for name in selected)
        return "\n".join(lines)
    if args.keys() - FIELDS:
        raise PackError("Unknown argument")
    tags, skills = args.get("tags", []), args.get("skills", [])
    if any(
        not isinstance(xs, list) or len(xs) > MAX_ARGS or not all(valid(x) for x in xs)
        for xs in (tags, skills)
    ):
        raise PackError("Use up to 12 valid IDs in each selector")
    if "profile" in args:
        skills = [*pack.resolve_profile(args["profile"]), *skills]
    if not (tags or skills):
        raise PackError(
            "Supply tags or skill IDs, or call without arguments to list them"
        )
    budget = args.get("budget", 1600)
    if type(budget) is not int or not 1 <= budget <= MAX_BYTES:
        raise PackError("Budget must be an integer between 1 and 32768")
    have = args.get("have")
    if "have" in args and (
        not isinstance(have, str) or not re.fullmatch(r"new|[0-9a-f]{64}", have)
    ):
        raise PackError("Expected 'new' or a prior content digest")
    result = plan(pack, budget, tags, skills, count)
    if not result.selected:
        raise PackError("No skills fit the budget")
    if have == result.digest:
        return UNCHANGED
    output = (
        result.text if have is None else f"Digest: {result.digest}\n\n{result.text}"
    )
    if byte_count(output) > MAX_BYTES:
        raise PackError("Response exceeds 32 KiB; lower the budget")
    return output


def build_server(pack, count=byte_count, unit="utf8_bytes"):
    server = Server("SkillSlice")
    selector = {"type": "array", "items": {"type": "string"}, "maxItems": MAX_ARGS}
    tool = types.Tool(
        name=SLICE,
        description=(
            f"{CATALOG_QUERY} Otherwise load selected skills and dependencies. "
            f"Query suggests without loading. Budget unit: {unit}. have='new' returns a digest; send that digest only "
            "while you retain the prior text."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "find": {"type": "string", "maxLength": 48},
                "profile": {"type": "string", "maxLength": 48},
                "query": {"type": "string", "maxLength": 512},
                "page": {"type": "integer", "minimum": 1, "maximum": MAX_PAGES},
                "tags": selector,
                "skills": selector,
                "budget": {"type": "integer", "minimum": 1, "maximum": MAX_BYTES},
                "have": {"type": "string", "maxLength": 64},
            },
            "additionalProperties": False,
        },
        annotations=types.ToolAnnotations(readOnlyHint=True, openWorldHint=False),
    )

    @server.list_tools()
    async def tools():
        return [tool]

    # Custom validation returns small errors without echoing model-supplied values.
    @server.call_tool(validate_input=False)
    async def call_tool(name, args):
        if name != SLICE:
            return response("Unknown tool", error=True)
        try:
            # Read again: the rules may have changed since the server started.
            return response(handle(Pack.load(pack.root), count, args))
        except PackError as exc:
            # The public text has no local path and no echoed argument.
            return response(exc.public, error=True)

    return server


def serve(pack, count, unit):
    server = build_server(pack, count, unit)

    async def start():
        async with stdio_server() as (read, write):
            await server.run(read, write, server.create_initialization_options())

    run(start)
