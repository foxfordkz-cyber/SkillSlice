import json
import re
import sys
import unittest
from pathlib import Path

from skillslice.cli import BACKEND
from skillslice.core import Pack, plan
from skillslice.routing import assess
from skillslice.setup_config import CLIENTS, config_for, launch_argv

GUIDE = Path(__file__).resolve().parents[1] / "integrations" / "client-configs.md"


class ConfigTests(unittest.TestCase):
    def test_generated_launch_uses_venv_path_and_isolation(self):
        argv = launch_argv(Path("local pack"), Path("tokenizer.json"))
        self.assertEqual(argv[0], str(Path(sys.executable).absolute()))
        self.assertEqual(argv[1:4], ["-I", "-m", "skillslice.cli"])
        self.assertTrue(Path(argv[5]).is_absolute())
        self.assertEqual(argv[6:8], ["serve", "--tokenizer"])
        self.assertTrue(Path(argv[8]).is_absolute())

    def test_json_clients_round_trip_windows_paths(self):
        argv = [r"C:\Users\Ada Lovelace\venv\Scripts\python.exe", "-I", "serve"]
        for client in set(CLIENTS) - {"codex"}:
            conf = json.loads(config_for(client, argv))
            key = "servers" if client == "vscode" else "mcpServers"
            self.assertEqual(conf[key]["skillslice"]["command"], argv[0])
            self.assertEqual(conf[key]["skillslice"]["args"], argv[1:])

    def test_codex_config_uses_only_launch_fields(self):
        data = config_for("codex", ["/path with spaces/bin/python", "-I", "serve"])
        self.assertEqual(
            data,
            '[mcp_servers.skillslice]\ncommand = "/path with spaces/bin/python"\n'
            'args = ["-I", "serve"]\n',
        )


class ClientGuideTests(unittest.TestCase):
    def test_the_example_calls_work_with_the_default_pack(self):
        text = GUIDE.read_text(encoding="utf-8")
        pack = Pack.load(BACKEND)
        calls = [
            json.loads(x) for x in re.findall(r"`(?:load_context\()?(\{.*?\})", text)
        ]
        first, question, answer = calls
        cards = pack.resolve_profile(first["profile"])
        selected = plan(pack, first["budget"], explicit=cards).selected
        named = re.search(r"returns the cards (.*?)\.", text, re.DOTALL)[1]
        self.assertEqual(re.findall(r"`(.*?)`", named), list(selected))
        self.assertEqual(assess(question["query"], pack).profile, answer["profile"])
        plan(pack, answer["budget"], explicit=pack.resolve_profile(answer["profile"]))
