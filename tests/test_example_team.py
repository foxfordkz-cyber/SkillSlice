"""The example team, its measurement and the README must stay true."""

import importlib.util
import io
import json
import re
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

from skillslice.core import Pack, PackError, byte_count
from skillslice.native_export import build_native
from skillslice.verify_suite import verify_suite

ROOT = Path(__file__).resolve().parents[1]
TEAM = ROOT / "examples" / "parcel-team"
SPEC = importlib.util.spec_from_file_location(
    "measure_tasks", ROOT / "scripts" / "measure_tasks.py"
)
measure_tasks = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(measure_tasks)


class ExampleTeamTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.team = Path(temp.name).resolve() / "team"
        shutil.copytree(TEAM, self.team)

    def stale(self):
        report = verify_suite(
            Pack.load(self.team / "rules"), self.team / "skillslice.verify.json"
        )
        return [
            row["profile"] for row in report["exports"] if row["status"] != "current"
        ]

    def test_every_profile_has_a_current_skill(self):
        self.assertEqual(self.stale(), [])
        inventory = json.loads(
            (TEAM / "skillslice.verify.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            [row["profile"] for row in inventory["exports"]],
            list(Pack.load(TEAM / "rules").profiles),
        )

    def test_one_changed_rule_makes_three_skills_stale(self):
        # Both READMEs promise exactly this.
        with (self.team / "rules" / "logging.md").open("a", encoding="utf-8") as card:
            card.write("- One more rule.\n")
        names = ["background-job", "courier-integration", "release"]
        self.assertEqual(self.stale(), names)
        pack = Pack.load(self.team / "rules")
        for profile in names:
            name, text = build_native(pack, profile, 5000)
            (self.team / "skills" / name / "SKILL.md").write_bytes(text.encode())
        self.assertEqual(self.stale(), [])

    def test_measurement_document_is_current(self):
        with mock.patch("sys.argv", ["measure_tasks.py", "--check"]):
            self.assertEqual(measure_tasks.main(), 0)
        document = self.team / "MEASUREMENT.md"
        text = document.read_text(encoding="utf-8")
        document.write_text(text.replace("8,240", "8,241", 1), encoding="utf-8")
        with (
            mock.patch("sys.argv", ["measure_tasks.py", "--check"]),
            mock.patch.object(measure_tasks, "DOCUMENT", document),
            redirect_stderr(io.StringIO()) as err,
        ):
            self.assertEqual(measure_tasks.main(), 1)
        self.assertIn("--update", err.getvalue())

    def test_ten_tasks_are_measured_and_a_missing_rule_is_an_error(self):
        path = self.team / "tasks.json"
        tasks = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(len(tasks), 10)
        with mock.patch.object(measure_tasks, "TEAM", self.team):
            self.assertEqual(len(measure_tasks.measure(byte_count)["rows"]), 10)
            # A small number must not come from a skill without a needed card.
            tasks[-1]["needs"] = ["testing"]
            path.write_text(json.dumps(tasks), encoding="utf-8")
            with self.assertRaisesRegex(PackError, "needs .'testing'."):
                measure_tasks.measure(byte_count)
            path.write_text("[]", encoding="utf-8")
            (self.team / "rules" / "release.md").write_text("- x\n", encoding="utf-8")
            with self.assertRaisesRegex(PackError, "stale"):
                measure_tasks.measure(byte_count)


class ReadmeTests(unittest.TestCase):
    def setUp(self):
        self.readme = (ROOT / "README.md").read_text(encoding="utf-8")

    def test_readme_quotes_the_counted_numbers(self):
        result = measure_tasks.measure(byte_count)
        text = " ".join(self.readme.replace("\n> ", "\n").split())
        self.assertIn(measure_tasks.headline(result, "bytes"), text)
        whole, everything = result["one_file"], result["all_skills"]
        self.assertEqual(round(everything / whole, 1), 2.0, "README says twice")

    def test_json_in_the_readme_is_a_valid_pack(self):
        cards, *profiles = re.findall(r"```json\n(.*?)```", self.readme, re.DOTALL)
        self.assertEqual(len(profiles), 2)
        for profile in profiles:
            with self.subTest(profile), tempfile.TemporaryDirectory() as temp:
                root = Path(temp).resolve()
                (root / "pack.json").write_text(cards, encoding="utf-8")
                (root / "profiles.json").write_text(profile, encoding="utf-8")
                pack = Pack.load(root)
                for name in pack.manifest:
                    (root / f"{name}.md").write_text("Rule.\n", encoding="utf-8")
                name, text = build_native(pack, "api-contract", 5000)
                self.assertEqual(name, "skillslice-api-contract")
                self.assertIn("## api-errors", text)


if __name__ == "__main__":
    unittest.main()
