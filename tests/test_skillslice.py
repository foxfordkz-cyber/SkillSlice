import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path

from skillslice.cli import DEFAULT
from skillslice.core import MAX_FILE, Pack, PackError, plan


class PackTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def make_pack(self, rows):
        (self.root / "pack.json").write_text(json.dumps(rows), encoding="utf-8")
        return Pack.load(self.root)

    def single(self):
        return self.make_pack([{"id": "a", "tags": ["api"], "requires": []}])

    def test_dependency_order_no_duplicates_and_measured_output(self):
        pack = Pack.load(DEFAULT)
        p = plan(pack, 3000, explicit=("release", "ci"))
        self.assertLess(p.selected.index("tests"), p.selected.index("ci"))
        self.assertLess(p.selected.index("threat-model"), p.selected.index("release"))
        self.assertEqual(len(set(p.selected)), len(p.selected))
        self.assertEqual(p.spent, len(p.text.encode()))
        self.assertEqual(p.digest, sha256(p.text.encode()).hexdigest())

    def test_explicit_skills_do_not_fit_fail_atomically(self):
        with self.assertRaises(PackError):
            plan(Pack.load(DEFAULT), 10, explicit=("release",))

    def test_ranked_budget_reports_omissions_and_never_cuts(self):
        pack = Pack.load(DEFAULT)
        a = plan(pack, 1100, ("api", "quality"))
        b = plan(pack, 1100, ("quality", "api", "quality"))
        self.assertEqual(a, b)
        self.assertIn("review", a.omitted)
        self.assertEqual(a.selected, ("api", "tests", "ci"))
        self.assertLessEqual(a.spent, 1100)

    def test_manifest_rejects_traversal_and_cycle(self):
        with self.assertRaises(PackError):
            self.make_pack([{"id": "../outside", "tags": [], "requires": []}])
        with self.assertRaises(PackError):
            self.make_pack([{"id": "a", "tags": [], "requires": ["a"]}])

    def test_rejects_empty_oversized_and_non_utf8_files(self):
        pack = self.single()
        for payload in (b"", b"x" * (MAX_FILE + 1), b"\xff\xff"):
            (self.root / "a.md").write_bytes(payload)
            with self.assertRaises(PackError):
                pack.body("a")

    def test_rejects_symlink(self):
        pack = self.single()
        local = self.root / "local.md"
        local.write_text("unrelated", encoding="utf-8")
        try:
            (self.root / "a.md").symlink_to(local)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaises(PackError):
            pack.body("a")

    def test_rejects_hard_link(self):
        pack = self.single()
        local = self.root / "local.md"
        local.write_text("unrelated", encoding="utf-8")
        try:
            os.link(local, self.root / "a.md")
        except (OSError, NotImplementedError):
            self.skipTest("hard links unavailable")
        with self.assertRaises(PackError):
            pack.body("a")

    def test_bundled_rules_work_when_the_installer_made_hard_links(self):
        # uv links the installed files to its cache instead of copying them.
        cache, site = self.root / "cache", self.root / "site"
        shutil.copytree(DEFAULT.parent, cache)
        try:
            shutil.copytree(cache, site / "skillslice", copy_function=os.link)
        except (OSError, NotImplementedError):
            self.skipTest("hard links unavailable")
        got = subprocess.run(
            [sys.executable, "-m", "skillslice.cli", "audit"],
            env={**os.environ, "PYTHONPATH": str(site)},
            cwd=self.root,
            capture_output=True,
            check=False,
        )
        self.assertEqual(got.returncode, 0, got.stderr)

    def test_invalid_local_profile_is_rejected(self):
        self.single()
        (self.root / "profiles.json").write_text(
            '{"wrong": ["missing"]}', encoding="utf-8"
        )
        with self.assertRaises(PackError):
            Pack.load(self.root)

    def test_named_workflow_is_atomic_in_cli(self):
        short = self.run_cli("render", "--profile", "medical-data", "--budget", "1000")
        self.assertEqual((short.returncode, short.stdout), (2, b""))
        good = self.run_cli("render", "--profile", "medical-data", "--budget", "1400")
        self.assertEqual(good.returncode, 0, good.stderr)
        self.assertIn(b"## privacy", good.stdout)
        self.assertIn(b"## health-access-review", good.stdout)

    def test_unselected_skill_is_not_opened(self):
        (self.root / "a.md").write_text("use typed routes", encoding="utf-8")
        pack = self.make_pack(
            [
                {"id": "a", "tags": ["api"], "requires": []},
                {"id": "b", "tags": ["other"], "requires": []},
            ]
        )
        self.assertEqual(plan(pack, 1000, ("api",)).selected, ("a",))

    def run_cli(self, *args):
        return subprocess.run(
            [
                sys.executable,
                "-m",
                "skillslice.cli",
                *([] if args and args[0] == "--pack" else ["--bundled", "extended"]),
                *args,
            ],
            capture_output=True,
            check=False,
        )

    def test_secret_fails_without_emitting_credential_or_context(self):
        self.single()
        fake = "ghp_" + "a" * 30
        (self.root / "a.md").write_text(fake, encoding="utf-8")
        r = self.run_cli(
            "--pack", str(self.root), "render", "--skill", "a", "--budget", "1000"
        )
        self.assertEqual(r.returncode, 2)
        self.assertEqual(r.stdout, b"")
        self.assertNotIn(fake.encode(), r.stderr)
        self.assertIn(b"Possible credential", r.stderr)

    def test_stdout_payload_equals_manifest_and_without_filesystem_effects(self):
        params = ("--tag", "release", "--budget", "1900")
        manifest = self.run_cli("plan", *params)
        rendered = self.run_cli("render", *params)
        self.assertEqual((manifest.returncode, rendered.returncode), (0, 0))
        data = json.loads(manifest.stdout)
        self.assertEqual(data["digest"], sha256(rendered.stdout).hexdigest())
        self.assertEqual(data["spent"], len(rendered.stdout))

    def test_mistyped_tag_and_empty_render_fail_without_output(self):
        unknown = self.run_cli("compare", "--tag", "does-not-exist", "--budget", "1000")
        tiny = self.run_cli("render", "--tag", "api", "--budget", "1")
        self.assertEqual((unknown.returncode, unknown.stdout), (2, b""))
        self.assertEqual((tiny.returncode, tiny.stdout), (2, b""))

    def test_local_tokenizer_counts_untruncated_context(self):
        try:
            from tokenizers import Tokenizer
            from tokenizers.models import WordLevel
            from tokenizers.pre_tokenizers import Whitespace
        except ImportError:
            self.skipTest("optional tokenizers dependency not installed")
        tokenizer = Tokenizer(WordLevel({"[UNK]": 0}, unk_token="[UNK]"))
        tokenizer.pre_tokenizer = Whitespace()
        tokenizer.enable_truncation(max_length=1)
        tokenizer_file = self.root / "tokenizer.json"
        tokenizer.save(str(tokenizer_file))
        params = ("--skill", "api", "--tokenizer", str(tokenizer_file))
        manifest = self.run_cli("plan", *params, "--budget", "1000")
        self.assertEqual(manifest.returncode, 0, manifest.stderr)
        data = json.loads(manifest.stdout)
        self.assertEqual(data["unit"], "local_tokenizer_tokens")
        self.assertGreater(data["spent"], 1)
        too_short = self.run_cli("render", *params, "--budget", "1")
        self.assertEqual((too_short.returncode, too_short.stdout), (2, b""))


if __name__ == "__main__":
    unittest.main()
