import os
import sys
import unittest
from datetime import timedelta

from skillslice.cli import DEFAULT
from skillslice.core import Pack, plan

try:
    from anyio import fail_after
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
except ImportError:
    ClientSession = None


@unittest.skipUnless(ClientSession, "install .[mcp] for stdio integration")
class StdioTests(unittest.IsolatedAsyncioTestCase):
    async def test_stdio_handshake_read_only_tools_and_budget(self):
        env = {}
        if "PYTHONPATH" in os.environ:
            env["PYTHONPATH"] = os.environ["PYTHONPATH"]
        spec = StdioServerParameters(
            command=sys.executable,
            args=["-m", "skillslice.cli", "--bundled", "extended", "serve"],
            env=env,
        )
        with fail_after(15):
            async with (
                stdio_client(spec) as (read, write),
                ClientSession(read, write, timedelta(seconds=5)) as client,
            ):
                hello = await client.initialize()
                self.assertEqual(hello.serverInfo.name, "SkillSlice")
                tools = {t.name: t for t in (await client.list_tools()).tools}
                self.assertEqual(set(tools), {"load_context"})
                for tool in tools.values():
                    self.assertTrue(tool.annotations.readOnlyHint)
                    self.assertFalse(tool.annotations.openWorldHint)
                listed = await client.call_tool("load_context", {})
                self.assertFalse(listed.isError)
                self.assertIn("100 skills; page 1/13", listed.content[0].text)
                self.assertNotIn("Identify assets", listed.content[0].text)
                law = await client.call_tool(
                    "load_context", {"find": "legal", "page": 2}
                )
                self.assertIn("20 skills; page 2/3", law.content[0].text)
                self.assertEqual(len(law.content[0].text.splitlines()), 9)
                health = await client.call_tool("load_context", {"find": "health"})
                self.assertIn("health-deidentification", health.content[0].text)
                self.assertNotIn("Define intended recipients", health.content[0].text)
                suggested = await client.call_tool(
                    "load_context", {"query": "Tenant logs should be redacted"}
                )
                self.assertEqual(
                    suggested.content[0].text,
                    "Suggested profile: tenant-log-review. No skill text loaded.",
                )
                vague = await client.call_tool(
                    "load_context", {"query": "Review the logs"}
                )
                self.assertIn("No clear profile", vague.content[0].text)
                conflicting = await client.call_tool(
                    "load_context", {"query": "Tenant logs", "skills": ["privacy"]}
                )
                self.assertTrue(conflicting.isError)
                profiles = await client.call_tool("load_context", {"find": "profiles"})
                self.assertIn("9 profiles; page 1/2", profiles.content[0].text)
                run_profile = await client.call_tool(
                    "load_context", {"profile": "medical-data", "budget": 1400}
                )
                self.assertFalse(run_profile.isError)
                for name in (
                    "health-synthetic",
                    "health-access-review",
                    "privacy",
                    "threat-model",
                ):
                    self.assertIn(f"## {name}\n", run_profile.content[0].text)
                too_small = await client.call_tool(
                    "load_context", {"profile": "medical-data", "budget": 1000}
                )
                self.assertTrue(too_small.isError)
                self.assertNotIn("# SkillSlice context", too_small.content[0].text)
                p = plan(Pack.load(DEFAULT), 1100, ("api", "quality"))
                loaded = await client.call_tool(
                    "load_context", {"tags": ["api", "quality"], "budget": 1100}
                )
                self.assertFalse(loaded.isError)
                self.assertEqual(len(loaded.content), 1)
                self.assertEqual(loaded.content[0].text, p.text)
                self.assertIsNone(loaded.structuredContent)
                self.assertLessEqual(len(loaded.content[0].text.encode()), 1100)
                args = {"tags": ["api", "quality"], "budget": 1100}
                first = await client.call_tool("load_context", {**args, "have": "new"})
                digest, text = first.content[0].text.split("\n\n", 1)
                self.assertEqual(digest, f"Digest: {p.digest}")
                self.assertEqual(text, p.text)
                repeat = await client.call_tool(
                    "load_context", {**args, "have": p.digest}
                )
                self.assertEqual(
                    repeat.content[0].text, "Unchanged; reuse existing context."
                )
                miss = await client.call_tool(
                    "load_context", {**args, "have": "0" * 64}
                )
                self.assertEqual(miss.content[0].text, first.content[0].text)
                changed = await client.call_tool(
                    "load_context",
                    {"skills": ["threat-model"], "budget": 1100, "have": p.digest},
                )
                self.assertIn("## threat-model", changed.content[0].text)
                self.assertNotIn(p.digest, changed.content[0].text)
                for bad in (
                    {"skills": ["../outside"]},
                    {"skills": ["postgres"], "budget": 1},
                    {"skills": ["api"], "budget": 100_000},
                    {"tags": ["api"] * 13},
                    {"tags": ["api"], "have": "nonsense"},
                    {"profile": "invented-profile"},
                    {"tags": ["api"], "path": "/tmp/should-not-be-read"},
                ):
                    result = await client.call_tool("load_context", bad)
                    self.assertTrue(result.isError)
                    self.assertNotIn("# SkillSlice context", result.content[0].text)


if __name__ == "__main__":
    unittest.main()
