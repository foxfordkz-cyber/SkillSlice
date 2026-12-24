"""Wrong input must name the file, the line and the fix.

The ten numbered tests are the mistakes that looked most likely when the
README was followed by hand on Windows; there is no usage data behind the
order. Each test breaks a working two-card pack in one place, so the reported
line is the only thing wrong with it.
"""

import io
import json
import shlex
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from skillslice.cli import BACKEND, DEFAULT, main
from skillslice.core import Pack, PackError, byte_count
from skillslice.locate import line_of, syntax_error
from skillslice.native_export import export_command

try:
    from skillslice.mcp_server import handle
except ImportError:
    handle = None

PACK = """[
  {"id": "api-errors", "tags": ["fastapi"], "requires": []},
  {"id": "tenant-access", "tags": ["tenancy"], "requires": ["api-errors"]}
]
"""
PROFILES = """{
  "api-contract": {
    "description": "Change an endpoint.",
    "skills": ["tenant-access"],
    "signals": [["fastapi", "http"], ["errors", "contract"]]
  },
  "tenancy": ["tenant-access"]
}
"""
INVENTORY = """{
  "version": 1,
  "exports": [
    {
      "profile": "api-contract",
      "file": "skillslice-api-contract/SKILL.md",
      "budget": 2000
    }
  ]
}
"""


def run(*argv):
    out, err = io.BytesIO(), io.BytesIO()
    stdout = io.TextIOWrapper(out, encoding="utf-8", newline="\n")
    stderr = io.TextIOWrapper(err, encoding="utf-8", newline="\n")
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = main([str(x) for x in argv])
    stdout.flush()
    stderr.flush()
    result = code, out.getvalue().decode(), err.getvalue().decode()
    stdout.detach()
    stderr.detach()
    return result


class Workspace(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.pack = self.root / "rules"
        self.pack.mkdir()
        self.write("pack.json", PACK)
        self.write("profiles.json", PROFILES)
        self.write("api-errors.md", "Return one error envelope.\n")
        self.write("tenant-access.md", "Take the tenant from the token.\n")
        self.inventory = self.root / "skillslice.verify.json"
        self.inventory.write_text(INVENTORY, encoding="utf-8")
        self.skill = self.root / "skillslice-api-contract" / "SKILL.md"
        self.skill.parent.mkdir()
        # The untouched workspace is valid, so every error below has one cause.
        self.assertEqual(self.export("--output", self.skill)[0], 0)
        self.assertEqual(self.cli("verify-suite", self.inventory)[0], 0)

    def write(self, name, text):
        data = text if isinstance(text, bytes) else text.encode("utf-8")
        (self.pack / name).write_bytes(data)

    def change(self, name, old, new):
        path = self.inventory if name == self.inventory.name else self.pack / name
        text = path.read_text(encoding="utf-8")
        self.assertEqual(text.count(old), 1, old)
        path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")

    def cli(self, *argv):
        return run("--pack", self.pack, *argv)

    def export(self, *extra, profile="api-contract", budget=2000):
        return self.cli("export", "--profile", profile, "--budget", budget, *extra)

    def assert_error(self, result, where, problem, fix):
        """where is "file:line" or "file" when no line can be right."""
        code, out, err = result
        self.assertEqual((code, out), (2, ""), err)
        self.assertEqual(err.count("\n"), 1, "one line, no traceback")
        name, _, line = where.partition(":")
        expected = f"skillslice: {self.root / name}{':' + line if line else ''}: "
        self.assertTrue(err.startswith(expected), f"{err!r} is not at {expected!r}")
        before, _, after = err.partition(" Fix: ")
        self.assertIn(problem, before)
        self.assertIn(fix, after)


class TenLikelyMistakesTests(Workspace):
    def test_01_comma_after_the_last_card(self):
        self.change("pack.json", '["api-errors"]}\n', '["api-errors"]},\n')
        self.assert_error(
            self.cli("audit"),
            "rules/pack.json:3",
            "comma after the last item",
            "delete that comma",
        )

    def test_02_missing_comma_between_cards(self):
        self.change("pack.json", '"requires": []},\n', '"requires": []}\n')
        self.assert_error(
            self.cli("audit"),
            "rules/pack.json:2",
            "a comma is missing",
            "add the comma",
        )

    def test_03_misspelled_field(self):
        self.change("pack.json", '"requires": ["api-errors"]', '"require": []')
        self.assert_error(
            self.cli("audit"),
            "rules/pack.json:3",
            "unknown field 'require' in card 2",
            'rename it to "requires"',
        )

    def test_04_id_with_an_underscore(self):
        self.change("pack.json", '"id": "tenant-access"', '"id": "Tenant_access"')
        self.assert_error(
            self.cli("audit"),
            "rules/pack.json:3",
            "invalid card ID 'Tenant_access'",
            'for example "tenant-access"',
        )

    def test_05_required_card_does_not_exist(self):
        self.change("pack.json", '["api-errors"]', '["api-error"]')
        self.assert_error(
            self.cli("audit"),
            "rules/pack.json:3",
            'card "tenant-access" requires "api-error"',
            'did you mean "api-errors"?',
        )

    def test_06_card_without_a_markdown_file(self):
        (self.pack / "tenant-access.md").unlink()
        self.assert_error(
            self.cli("audit"),
            "rules/pack.json:3",
            'card "tenant-access" has no file tenant-access.md',
            f"create {self.pack / 'tenant-access.md'}",
        )

    def test_07_card_saved_in_a_windows_encoding(self):
        text = "Return one envelope.\nПроверь арендатора.\n"
        self.write("api-errors.md", text.encode("cp1251"))
        self.assert_error(
            self.cli("audit"),
            "rules/api-errors.md:2",
            "not valid UTF-8 here",
            "save it as UTF-8",
        )
        self.write("api-errors.md", text.encode("utf-16"))
        self.assert_error(
            self.cli("audit"),
            "rules/api-errors.md:1",
            "the file is UTF-16",
            "save it as UTF-8",
        )

    def test_08_profile_names_an_unknown_card(self):
        self.change(
            "profiles.json", '"skills": ["tenant-access"]', '"skills": ["tenant"]'
        )
        self.assert_error(
            self.cli("profiles"),
            "rules/profiles.json:4",
            'profile "api-contract" names card "tenant"',
            'did you mean "tenant-access"?',
        )

    def test_09_unknown_profile_on_the_command_line(self):
        self.assert_error(
            self.export(profile="api-contracts"),
            "rules/profiles.json",
            "no profile 'api-contracts' in this pack",
            'did you mean "api-contract"?',
        )

    def test_10_budget_too_small(self):
        size = len(self.skill.read_bytes())
        self.assert_error(
            self.export(budget=size - 1),
            "rules/profiles.json:2",
            f"needs a budget of {size} for the complete SKILL.md",
            f"raise the budget to at least {size}",
        )
        self.change(self.inventory.name, "2000", str(size - 1))
        self.assert_error(
            self.cli("verify-suite", self.inventory),
            "skillslice.verify.json:7",
            f"needs {size} bytes",
            f"raise it to at least {size}",
        )
        # The advice is exact: the size it names is accepted.
        self.assertEqual(self.export(budget=size)[0], 0)


class MoreMistakesTests(Workspace):
    def test_wrong_pack_path(self):
        self.assert_error(
            run("--pack", self.root / "rule", "audit"),
            "rule",
            "pack directory not found",
            "contains pack.json",
        )
        self.assert_error(
            run("--pack", self.pack / "pack.json", "audit"),
            "rules/pack.json",
            "not a pack directory",
            f"--pack {self.pack}",
        )
        (self.pack / "pack.json").unlink()
        self.assert_error(
            self.cli("audit"), "rules/pack.json", "file not found", "create it"
        )

    def test_cards_that_require_each_other(self):
        self.change("pack.json", '"requires": []', '"requires": ["tenant-access"]')
        self.assert_error(
            self.cli("audit"),
            "rules/pack.json:3",
            "api-errors -> tenant-access -> api-errors",
            'remove "api-errors" from "requires" of "tenant-access"',
        )

    def test_names_defined_twice(self):
        self.change("pack.json", '"id": "tenant-access"', '"id": "api-errors"')
        self.assert_error(
            self.cli("audit"),
            "rules/pack.json:3",
            'card "api-errors" is already defined on line 2',
            "rename or delete",
        )
        self.write("pack.json", PACK)
        # json.loads would keep the second profile and drop the first silently.
        self.change("profiles.json", '"tenancy"', '"api-contract"')
        self.assert_error(
            self.cli("audit"),
            "rules/profiles.json:7",
            "'api-contract' is already defined on line 2",
            "rename or delete",
        )

    def test_a_name_defined_twice_above_a_syntax_error(self):
        # A half-finished merge has both. A traceback exits with 1, which CI
        # reads as a stale skill.
        twice = PROFILES.replace('"signals"', '"skills": [], "signals"')
        for old, new in (
            ('  "tenancy"', '<<<<<<< HEAD\n  "tenancy"'),
            ('  "tenancy": ["tenant-access"]\n}\n', '  "tenancy": '),
        ):
            with self.subTest(new):
                self.assertEqual(twice.count(old), 1)
                self.write("profiles.json", twice.replace(old, new))
                self.assert_error(
                    self.cli("verify-suite", self.inventory),
                    "rules/profiles.json:7",
                    "invalid JSON",
                    "correct the JSON there",
                )

    def test_json_saved_with_a_byte_order_mark_or_empty(self):
        self.write("pack.json", b"\xef\xbb\xbf" + PACK.encode())
        self.assert_error(
            self.cli("audit"), "rules/pack.json:1", "byte order mark", "without BOM"
        )
        self.write("pack.json", b"")
        self.assert_error(
            self.cli("audit"), "rules/pack.json:1", "the file is empty", "write"
        )

    def test_empty_card_and_hidden_credential(self):
        self.write("api-errors.md", b"\n \n")
        self.assert_error(
            self.cli("audit"), "rules/api-errors.md:1", "empty", "write the rule"
        )
        token = "ghp_" + "a" * 30
        self.write("api-errors.md", f"Call the API.\n\nUse {token}\n")
        result = self.cli("audit")
        self.assert_error(
            result, "rules/api-errors.md:3", "Possible credential", "remove it"
        )
        self.assertNotIn(token, result[2])

    def test_a_credential_in_a_prefixed_setting(self):
        for name in ("password", "DB_PASSWORD", "STRIPE_API_KEY", "app.access_token"):
            with self.subTest(name):
                self.write("api-errors.md", f'Settings:\n\n{name} = "abcdefgh12345"\n')
                self.assert_error(
                    self.cli("audit"),
                    "rules/api-errors.md:3",
                    "Possible credential",
                    "remove it",
                )
        # A name without a value and a value from the environment are fine.
        self.write(
            "api-errors.md",
            'Read `DB_PASSWORD`.\n\nDB_PASSWORD = os.environ["DB_PASSWORD"]\n',
        )
        self.assertEqual(self.cli("audit")[0], 0)

    def test_signals_that_are_not_two_groups(self):
        self.change("profiles.json", '[["fastapi", "http"], ', "[")
        self.assert_error(
            self.cli("suggest", "errors"),
            "rules/profiles.json:5",
            '"signals" must be two non-empty lists',
            "write [[",
        )

    def test_output_path(self):
        self.assert_error(
            self.export("--output", self.root / "SKILL.md"),
            "SKILL.md",
            "directory with its own name",
            str(Path("skillslice-api-contract", "SKILL.md")),
        )
        absent = self.root / "out" / "skillslice-api-contract"
        self.assert_error(
            self.export("--output", absent / "SKILL.md"),
            "out/skillslice-api-contract",
            "does not exist",
            "mkdir",
        )
        self.assert_error(
            self.export("--output", self.skill),
            "skillslice-api-contract/SKILL.md",
            "already exists",
            "delete it",
        )

    def test_inventory_entries(self):
        for old, new, line, problem, fix in (
            ('"budget": 2000', '"budget": "2000"', 7, "invalid budget", "whole number"),
            ('"budget"', '"limit"', 7, "unknown field 'limit'", "remove it"),
            ('"api-contract"', '"api-contrakt"', 5, "no profile", "api-contract"),
            ("skillslice-api-contract/", "../x/", 6, "invalid path", "without .."),
            ("skillslice-api-contract/", "x/", 6, "does not end in", "name the dir"),
            ('"version": 1', '"version": 2', 2, "version", 'write "version": 1'),
        ):
            with self.subTest(new):
                self.inventory.write_text(INVENTORY, encoding="utf-8")
                self.change(self.inventory.name, old, new)
                self.assert_error(
                    self.cli("verify-suite", self.inventory),
                    f"skillslice.verify.json:{line}",
                    problem,
                    fix,
                )

    def test_pack_with_no_profiles_yet(self):
        (self.pack / "profiles.json").unlink()
        self.assert_error(
            self.export(),
            "rules/profiles.json",
            "this pack has no profiles",
            '{"api-contract": {"skills": ["api-errors"]}}',
        )

    def test_arguments_that_belong_to_no_file(self):
        for argv, problem, fix in (
            (("plan", "--tag", "Fast API"), "'Fast API'", 'example "fast-api"'),
            (("plan", "--skill", "api-errors"), "the budget 0", "from 1 to 1000000"),
            (("export", "--profile", "api-contract"), "the budget 0", "from 1 to"),
            (("explain", "--profile", "api-contract"), "the budget 0", "from 1 to"),
        ):
            with self.subTest(argv):
                budget = 900 if "--tag" in argv else 0
                code, out, err = self.cli(*argv, "--budget", budget)
                self.assertEqual((code, out), (2, ""))
                before, _, after = err.partition(" Fix: ")
                self.assertIn(problem, before)
                self.assertIn(fix, after)

    def test_pack_is_accepted_before_and_after_the_command(self):
        before = self.export()
        arguments = ("--profile", "api-contract", "--budget", 2000)
        self.assertEqual(before[0], 0)
        self.assertEqual(run("export", "--pack", self.pack, *arguments), before)
        # Without --pack the bundled rules are used, wherever --bundled is.
        self.assertNotEqual(run("export", *arguments), before)
        extended = run("--bundled", "extended", "list")
        self.assertEqual(run("list", "--bundled", "extended"), extended)
        self.assertNotEqual(run("list"), extended)
        for argv in (
            ("--pack", self.pack, "--bundled", "extended", "list"),
            ("--pack", self.pack, "list", "--bundled", "extended"),
        ):
            with self.assertRaises(SystemExit) as stopped:
                run(*argv)
            self.assertEqual(stopped.exception.code, 2)

    def test_unknown_tag_and_card(self):
        self.assert_error(
            self.cli("plan", "--tag", "fast-api", "--budget", 900),
            "rules/pack.json",
            "no card has the requested tags",
            "'fast-api': did you mean \"fastapi\"?",
        )
        self.assert_error(
            self.cli("plan", "--skill", "tenant", "--budget", 900),
            "rules/pack.json",
            "no card 'tenant' in this pack",
            'did you mean "tenant-access"?',
        )

    def test_deeply_nested_and_unusual_json_never_crashes(self):
        for text in (
            "[" * 900 + "]" * 900,
            '[{"id": {"a": {"b": {"c": {"d": 1}}}}, "tags": [], "requires": []}]',
            '"text"',
            "{}",
            "[null]",
            "[[1, 2]]",
            '[{"id": "a", "tags": "x", "requires": []}]',
            "[1 2]",
            "{'id': 1}",
            "[",
        ):
            with self.subTest(text[:40]):
                self.write("pack.json", text)
                code, out, err = self.cli("audit")
                self.assertEqual((code, out), (2, ""))
                self.assertIn(" Fix: ", err)
                self.assertNotIn("Traceback", err)


class JsonPositionTests(unittest.TestCase):
    def test_trailing_comma_has_one_line_on_every_python(self):
        # Up to 3.12 the parser stops at the bracket, from 3.13 at the comma.
        text = '[\n  "a",\n  "b",\n]'
        for position in (text.rindex(","), text.rindex("\n") + 1, text.index("]")):
            exc = json.JSONDecodeError("any wording", text, position)
            line, problem, fix = syntax_error(text, exc)
            self.assertEqual((line, fix), (3, "delete that comma"))
            self.assertIn("after the last item", problem)

    def test_line_of_a_key_an_item_and_an_absent_field(self):
        text = '{\r\n "a": [1,\r\n  {"b": "}],\\"",\r\n   "c": 2}]\r\n}\r\n'
        json.loads(text)
        for path, line in (
            ((), 1),
            (("a",), 2),
            (("a", 0), 2),
            (("a", 1), 3),
            (("a", 1, "c"), 4),
            (("a", 1, "absent"), 3),
            (("absent",), 1),
        ):
            self.assertEqual(line_of(text, path), line, path)


class DriftNoteTests(Workspace):
    def notes(self):
        code, out, err = self.cli("verify-suite", self.inventory)
        self.assertEqual(code, 1, err)
        self.assertFalse(json.loads(out)["ok"])
        native = self.cli(
            "verify-native", "--profile", "api-contract", "--budget", 2000, self.skill
        )
        self.assertEqual((native[0], native[2]), (1, err))
        return err

    def test_stale_and_missing_exports_say_how_to_rebuild(self):
        self.write("api-errors.md", "Return a different envelope.\n")
        self.assertIn("does not match the rules. Fix: change the rules", self.notes())
        self.skill.unlink()
        note = self.notes()
        self.assertIn("this export is missing. Fix: skillslice export ", note)
        # The advice is a command that works as printed.
        command = shlex.split(note.partition(" Fix: skillslice ")[2])
        self.assertEqual(run(*command), (0, "", ""))
        self.assertEqual(self.cli("verify-suite", self.inventory)[0], 0)

    def test_the_command_names_bundled_rules_by_their_option(self):
        path = Path("skillslice-x", "SKILL.md")
        for root, source in ((BACKEND, ""), (DEFAULT, " --bundled extended")):
            self.assertEqual(
                export_command(Pack.load(root), "x", 900, path),
                f'skillslice export{source} --profile x --budget 900 --output "{path}"',
            )

    def test_line_endings_are_named_as_the_only_difference(self):
        self.skill.write_bytes(self.skill.read_bytes().replace(b"\n", b"\r\n"))
        self.assertIn('Fix: add "*.md text eol=lf" to .gitattributes', self.notes())
        # Every card is there, so the report must not call one missing.
        report = json.loads(self.cli("verify-suite", self.inventory)[1])
        self.assertEqual(report["exports"][0]["missing_sections"], [])


@unittest.skipUnless(handle, "install .[mcp] to check the text an agent receives")
class PublicTextTests(Workspace):
    def test_mcp_text_has_no_path_and_no_echoed_argument(self):
        pack = Pack.load(self.pack)
        (self.pack / "tenant-access.md").unlink()
        for arguments in (
            {"profile": "api-contract"},
            {"profile": "invented-profile"},
            {"skills": ["invented-card"]},
            {"tags": ["invented-tag"]},
            {"skills": ["api-errors"], "budget": 1},
        ):
            with self.subTest(arguments), self.assertRaises(PackError) as caught:
                handle(pack, byte_count, arguments)
            text = caught.exception.public
            self.assertNotIn("invented", text)
            self.assertNotIn(self.root.name, text)
            self.assertNotIn(".json", text)


if __name__ == "__main__":
    unittest.main()
