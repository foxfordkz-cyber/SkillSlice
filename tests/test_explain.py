import json
import subprocess
import sys
import unittest

from skillslice.cli import DEFAULT
from skillslice.core import Pack, byte_count
from skillslice.explain import explain_profile
from skillslice.native_export import build_native


class ExplainTests(unittest.TestCase):
    def test_maps_dependency_origins_without_prompt_text(self):
        p = Pack.load(DEFAULT)
        result = explain_profile(p, "compatible-migration", 1800)
        nodes = {row["id"]: row for row in result["required"]}
        self.assertTrue(nodes["build-contract-testing"]["selected_by_profile"])
        self.assertFalse(nodes["tests"]["selected_by_profile"])
        self.assertIn("build-contract-testing", nodes["tests"]["required_by"])
        self.assertNotIn("body", result)
        self.assertNotIn(
            "Test behavior at the user-facing entry point", json.dumps(result)
        )

    def test_reported_minimum_matches_native_export(self):
        p = Pack.load(DEFAULT)
        name, built = build_native(p, "compatible-migration", 2400)
        self.assertEqual(name, "skillslice-compatible-migration")
        size = byte_count(built)
        report = explain_profile(p, "compatible-migration", size - 1, native=True)
        self.assertEqual(report["minimum_for_unchanged_profile"], size)
        self.assertEqual(report["short_by"], 1)
        self.assertFalse(report["fits"])
        self.assertTrue(
            explain_profile(p, "compatible-migration", size, native=True)["fits"]
        )

    def test_cli_returns_helpful_report_but_no_payload_on_budget_failure(self):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "skillslice.cli",
                "--bundled",
                "extended",
                "explain",
                "--profile",
                "compatible-migration",
                "--native",
                "--budget",
                "1900",
            ],
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        d = json.loads(result.stdout)
        self.assertTrue(d["short_by"] > 0)
        self.assertNotIn(b"# SkillSlice context", result.stdout)
