import json
import os
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from skillslice.core import Pack, Skill, byte_count, plan
from skillslice.native_export import build_native, write_new_skill
from skillslice.routing import assess
from skillslice.verify_suite import verify_suite

try:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
except ImportError:
    ClientSession = None


def make_pack(root):
    (root / "pack.json").write_text(
        json.dumps(
            [
                {"id": "base", "tags": ["queue"], "requires": []},
                {"id": "deliver", "tags": ["worker"], "requires": ["base"]},
            ]
        ),
        encoding="utf-8",
    )
    (root / "profiles.json").write_text(
        json.dumps(
            {
                "orchid": {
                    "skills": ["deliver"],
                    "description": "Orchid uses an explicit lease and durable acknowledgement.",
                    "signals": [["orchid"], ["delivery", "worker"]],
                    "context_guard": ["lease"],
                },
            }
        ),
        encoding="utf-8",
    )
    (root / "base.md").write_text(
        "Проверь lease before processing.\n", encoding="utf-8"
    )
    (root / "deliver.md").write_text("Persist acknowledgements.\n", encoding="utf-8")
    return Pack.load(root)


class CustomPackTests(unittest.TestCase):
    def test_declarative_custom_pack_full_cli_core_flow(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            pack = make_pack(root)
            self.assertEqual(
                assess("orchid delivery needs a lease", pack).profile, "orchid"
            )
            self.assertEqual(assess("orchid delivery", pack).status, "weak")
            p = plan(pack, 2000, explicit=pack.resolve_profile("orchid"))
            self.assertEqual(p.selected, ("base", "deliver"))
            name, text = build_native(pack, "orchid", 2000)
            self.assertIn("durable acknowledgement", text)
            export = root / name / "SKILL.md"
            export.parent.mkdir()
            write_new_skill(export, name, text)
            inventory = root / "check.json"
            inventory.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "exports": [
                            {
                                "profile": "orchid",
                                "file": f"{name}/SKILL.md",
                                "budget": 2000,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            self.assertTrue(verify_suite(pack, inventory)["ok"])
            for budget in (15, 60, 2000):
                self.assertEqual(
                    plan(pack, budget, tags=("queue", "worker")),
                    plan(
                        pack,
                        budget,
                        tags=("queue", "worker"),
                        count=lambda text: byte_count(text),
                    ),
                )

    def test_long_dependencies_do_not_require_recursion(self):
        xs = {
            f"n{i}": Skill(f"n{i}", (), (f"n{i + 1}",) if i < 1499 else ())
            for i in range(1500)
        }
        p = Pack(Path("."), xs)
        self.assertEqual(len(p.closure(("n0",))), 1500)


@unittest.skipUnless(ClientSession, "install .[mcp] to exercise custom-pack stdio")
class CustomPackMCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_custom_suggest_and_load_over_stdio(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            tempfile.TemporaryFile(mode="w+", encoding="utf-8") as logs,
        ):
            root = Path(folder)
            p = make_pack(root)
            env = (
                {"PYTHONPATH": os.environ["PYTHONPATH"]}
                if "PYTHONPATH" in os.environ
                else {}
            )
            api = StdioServerParameters(
                command=sys.executable,
                args=["-m", "skillslice.cli", "--pack", str(root), "serve"],
                env=env,
            )
            async with (
                stdio_client(api, errlog=logs) as (read, write),
                ClientSession(read, write, timedelta(seconds=5)) as session,
            ):
                await session.initialize()
                hint = await session.call_tool(
                    "load_context", {"query": "orchid worker lease"}
                )
                self.assertIn("Suggested profile: orchid", hint.content[0].text)
                real = await session.call_tool(
                    "load_context", {"profile": "orchid", "budget": 2000}
                )
                self.assertEqual(
                    real.content[0].text, plan(p, 2000, explicit=("deliver",)).text
                )
