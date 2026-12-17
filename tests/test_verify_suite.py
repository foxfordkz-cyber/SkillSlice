import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from skillslice.cli import DEFAULT
from skillslice.core import Pack, PackError
from skillslice.native_export import build_native
from skillslice.verify_suite import verify_suite


class SuiteTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.pack = Pack.load(DEFAULT)
        self.manifest = self.root / "checks.json"

    def create(self, profile):
        name, text = build_native(self.pack, profile, 2400)
        path = self.root / name / "SKILL.md"
        path.parent.mkdir()
        path.write_bytes(text.encode())
        return path

    def spec(self, *profiles):
        return [
            {"profile": x, "budget": 2400, "file": f"skillslice-{x}/SKILL.md"}
            for x in profiles
        ]

    def save(self, entries):
        self.manifest.write_text(json.dumps({"version": 1, "exports": entries}))

    def test_checks_concurrent_missing_and_stale_with_good_file_preserved(self):
        migration = self.create("compatible-migration")
        tenant = self.create("tenant-log-review")
        original = tenant.read_bytes()
        reduced = migration.read_bytes().split(b"## build-contract-testing", 1)[0]
        migration.write_bytes(reduced)
        self.save(
            self.spec("compatible-migration", "tenant-log-review", "medical-data")
        )
        got = subprocess.run(
            [
                sys.executable,
                "-m",
                "skillslice.cli",
                "--bundled",
                "extended",
                "verify-suite",
                str(self.manifest),
            ],
            capture_output=True,
            check=False,
        )
        self.assertEqual(got.returncode, 1, got.stderr)
        report = json.loads(got.stdout)
        self.assertEqual(report["checked"], 3)
        self.assertEqual(
            [x["status"] for x in report["exports"]], ["stale", "current", "missing"]
        )
        self.assertEqual(
            report["exports"][0]["missing_sections"], ["build-contract-testing"]
        )
        self.assertEqual(tenant.read_bytes(), original)
        self.assertEqual(migration.read_bytes(), reduced)

    def test_modified_prose_with_same_anchors_is_stale(self):
        exported = self.create("medical-data")
        exported.write_bytes(exported.read_bytes() + b"Changed\n")
        self.save(self.spec("medical-data"))
        out = verify_suite(self.pack, self.manifest)["exports"][0]
        self.assertEqual(out["status"], "stale")
        self.assertFalse(out["missing_sections"])

    def test_rejects_paths_and_duplicates(self):
        for path in (
            "../outside/SKILL.md",
            "/absolute/SKILL.md",
            r"C:\outside\SKILL.md",
            "x//SKILL.md",
        ):
            row = self.spec("medical-data")[0]
            self.save([{**row, "file": path}])
            with self.assertRaises(PackError):
                verify_suite(self.pack, self.manifest)
        self.save(self.spec("medical-data", "medical-data"))
        with self.assertRaises(PackError):
            verify_suite(self.pack, self.manifest)

    def test_directory_symlink_is_rejected(self):
        actual = self.root / "outside"
        actual.mkdir()
        try:
            (self.root / "skillslice-medical-data").symlink_to(
                actual, target_is_directory=True
            )
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        self.save(self.spec("medical-data"))
        with self.assertRaises(PackError):
            verify_suite(self.pack, self.manifest)

    def test_current_inventory(self):
        self.create("medical-data")
        self.save(self.spec("medical-data"))
        self.assertTrue(verify_suite(self.pack, self.manifest)["ok"])
