import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from skillslice.project_guide import GUIDE_FILES, guide_for


class ProjectGuideTests(unittest.TestCase):
    def test_generated_guides_are_bounded_and_examples_match(self):
        samples = Path(__file__).resolve().parents[1] / "integrations/guides"
        for client, expected in GUIDE_FILES.items():
            filename, text = guide_for(client)
            with self.subTest(client=client):
                self.assertEqual(filename, expected)
                self.assertLessEqual(len(text.encode()), 700)
                self.assertEqual((samples / filename).read_text(), text)
                self.assertIn("Do not load the catalog", text)
                self.assertNotIn("Make fixtures from invented patients", text)

    def test_existing_project_instructions_untouched(self):
        with tempfile.TemporaryDirectory() as directory:
            guide = Path(directory) / "AGENTS.md"
            guide.write_text("owner instructions", encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "skillslice.cli",
                    "guide",
                    "codex",
                    "--output",
                    str(guide),
                ],
                check=False,
                capture_output=True,
            )
            self.assertEqual(result.returncode, 2)
            self.assertEqual(guide.read_text(encoding="utf-8"), "owner instructions")

    def test_guide_requires_no_catalog(self):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "skillslice.cli",
                "--pack",
                "missing",
                "guide",
                "gemini",
            ],
            check=False,
            capture_output=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"SkillSlice project guidance", result.stdout)
