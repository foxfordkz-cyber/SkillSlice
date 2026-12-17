import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from skillslice.cli import DEFAULT
from skillslice.core import Pack, PackError, byte_count, plan
from skillslice.native_export import build_native


class NativeExportTests(unittest.TestCase):
    def test_native_body_is_exact_and_keeps_transitive_dependencies(self):
        pack = Pack.load(DEFAULT)
        for profile in pack.profiles:
            with self.subTest(profile=profile):
                name, output = build_native(pack, profile, 5000)
                _, header, body = output.split("---\n", 2)
                self.assertIn(f"name: {name}\n", header)
                self.assertTrue(json.loads(header.split("description: ", 1)[1]))
                self.assertEqual(
                    body[1:],
                    plan(pack, 5000, explicit=pack.resolve_profile(profile)).text,
                )
                self.assertNotIn("allowed-tools", header)

    def test_budget_includes_header_and_fails_closed(self):
        pack = Pack.load(DEFAULT)
        _, output = build_native(pack, "medical-data", 1500)
        exact = byte_count(output)
        self.assertEqual(build_native(pack, "medical-data", exact)[1], output)
        with self.assertRaises(PackError):
            build_native(pack, "medical-data", exact - 1)

    def test_output_never_overwrites_and_validates_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "skillslice-medical-data" / "SKILL.md"
            path.parent.mkdir()
            options = [
                sys.executable,
                "-m",
                "skillslice.cli",
                "--bundled",
                "extended",
                "export",
                "--profile",
                "medical-data",
                "--output",
                str(path),
            ]
            too_small = subprocess.run(
                [*options, "--budget", "1300"], capture_output=True, check=False
            )
            self.assertEqual(too_small.returncode, 2)
            self.assertFalse(path.exists())
            alright = subprocess.run(
                [*options, "--budget", "1500"], capture_output=True, check=False
            )
            self.assertEqual(alright.returncode, 0, alright.stderr)
            self.assertIn("health-access-review", path.read_text(encoding="utf-8"))
            path.write_text("do not overwrite", encoding="utf-8")
            second = subprocess.run(
                [*options, "--budget", "1500"], capture_output=True, check=False
            )
            self.assertEqual(second.returncode, 2)
            self.assertEqual(path.read_text(encoding="utf-8"), "do not overwrite")

    def test_detects_dropped_migration_guard_without_rewriting(self):
        pack = Pack.load(DEFAULT)
        name, body = build_native(pack, "compatible-migration", 2400)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / name / "SKILL.md"
            path.parent.mkdir()
            path.write_bytes(body.encode())
            launch = [
                sys.executable,
                "-m",
                "skillslice.cli",
                "--bundled",
                "extended",
                "verify-native",
                "--profile",
                "compatible-migration",
                "--budget",
                "2400",
                str(path),
            ]
            ok = subprocess.run(launch, capture_output=True, check=False)
            self.assertEqual(ok.returncode, 0, ok.stderr)
            self.assertIn(b"current", ok.stdout)
            tampered = body.split("## build-contract-testing", 1)[0]
            self.assertNotEqual(tampered, body)
            path.write_bytes(tampered.encode())
            fail = subprocess.run(launch, capture_output=True, check=False)
            self.assertEqual(fail.returncode, 1, fail.stderr)
            self.assertIn(b"stale", fail.stdout)
            self.assertEqual(path.read_bytes(), tampered.encode())

    def test_symlinked_input_is_not_verified(self):
        pack = Pack.load(DEFAULT)
        name, body = build_native(pack, "medical-data", 2400)
        with tempfile.TemporaryDirectory() as directory:
            local = Path(directory) / "local.md"
            local.write_bytes(body.encode())
            target = Path(directory) / name / "SKILL.md"
            target.parent.mkdir()
            try:
                target.symlink_to(local)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable")
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "skillslice.cli",
                    "--bundled",
                    "extended",
                    "verify-native",
                    "--profile",
                    "medical-data",
                    "--budget",
                    "2400",
                    str(target),
                ],
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 2)
            self.assertNotIn(b"current", result.stdout)


if __name__ == "__main__":
    unittest.main()
