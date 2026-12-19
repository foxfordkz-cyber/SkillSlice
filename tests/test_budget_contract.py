"""Black-box check of the all-or-nothing budget promise.

The oracle below is written from the documented output format only. It does
not import the planner, ``Pack.closure`` or any other selection helper: it
computes each dependency closure with its own breadth-first search and each
size by encoding the expected text. Every command is driven through
``skillslice.cli.main`` exactly as the console script calls it, so exit codes,
stdout and stderr are the contract under test.

Graphs are small and generated from fixed seeds, so a failure names the seed
and reproduces on any machine without network access or extra dependencies.
"""

import io
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from pathlib import Path

from skillslice.cli import main

SEEDS = range(40)
HEADER = "# SkillSlice context\n\n"
# Cyrillic, Kazakh letters, combining accents and emoji: 1-4 byte UTF-8 code
# points plus multi-code-point graphemes (ZWJ sequence and a flag).
WORDS = (
    "миграция",
    "блокировка",
    "қазақша",
    "әліпби",
    "ғимарат",
    "өріс",
    "ұзын",
    "үстел",
    "һәм",
    "іс",
    "ң",
    "e\u0301",
    "🙂",
    "👩\u200d💻",
    "🇰🇿",
    "lock",
    "ALTER",
    "#tag",
    "`code`",
)
DESCRIPTION_WORDS = ("Проверь", "миграцию", "қазақша", "өріс", "🙂", "🇰🇿", "lock")


def run(*argv):
    """Call the CLI entry point and capture its exact bytes."""
    out, err = io.BytesIO(), io.BytesIO()
    stdout = io.TextIOWrapper(out, encoding="utf-8", newline="\n")
    stderr = io.TextIOWrapper(err, encoding="utf-8", newline="\n")
    with redirect_stdout(stdout), redirect_stderr(stderr):
        try:
            code = main([str(x) for x in argv])
        except SystemExit as exc:  # argparse usage errors
            code = exc.code
    stdout.flush()
    stderr.flush()
    data = out.getvalue(), err.getvalue()
    stdout.detach()
    stderr.detach()
    return (code, *data)


def body_text(rng):
    lines = []
    for _ in range(rng.randint(1, 4)):
        lines.append(" ".join(rng.choice(WORDS) for _ in range(rng.randint(1, 6))))
    # Interior tabs are kept; trailing ASCII whitespace is dropped by the format.
    return (
        "\t".join(lines[:1])
        + "\n"
        + "\n".join(lines[1:])
        + rng.choice(("", "\n", "\n\n", "  \n", "\t\n \n"))
    )


def write_pack(root, cards, profiles):
    """cards: {id: (requires, body)}; profiles: {id: (roots, description)}."""
    rows = [{"id": k, "tags": ["t"], "requires": list(v[0])} for k, v in cards.items()]
    (root / "pack.json").write_text(json.dumps(rows), encoding="utf-8")
    (root / "profiles.json").write_text(
        json.dumps(
            {
                k: {"skills": list(roots), "description": desc}
                for k, (roots, desc) in profiles.items()
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    for key, (_, body) in cards.items():
        (root / f"{key}.md").write_bytes(body.encode("utf-8"))


def random_case(seed):
    rng = random.Random(seed)
    count = rng.randint(3, 7)
    ids = [f"card-{i}" for i in range(count)]
    cards = {}
    for index, key in enumerate(ids):
        earlier = ids[:index]
        deps = rng.sample(earlier, rng.randint(0, min(3, len(earlier))))
        cards[key] = (deps, body_text(rng))
    roots = rng.sample(ids, rng.randint(1, min(3, count)))
    if seed % 3 == 0:
        # Name a card that is also reached transitively: it must appear once.
        reached = [d for r in roots for d in cards[r][0] if d not in roots]
        if reached:
            roots.append(reached[0])
    description = " ".join(rng.choice(DESCRIPTION_WORDS) for _ in range(5))
    return cards, roots, description


class Oracle:
    """Expected output computed from the documented format, not the planner."""

    def __init__(self, cards, roots, profile, description):
        self.cards = cards
        self.profile = profile
        seen, queue = set(), list(roots)
        while queue:
            key = queue.pop(0)
            if key not in seen:
                seen.add(key)
                queue.extend(cards[key][0])
        self.closure = seen
        self.edges = {(parent, dep) for parent in seen for dep in cards[parent][0]}
        self.sections = {
            key: f"## {key}\n\n{cards[key][1].rstrip()}\n\n" for key in seen
        }
        self.body_size = len(HEADER.encode()) + sum(
            len(s.encode()) for s in self.sections.values()
        )
        self.front = (
            f"---\nname: skillslice-{profile}\n"
            f"description: {json.dumps(description, ensure_ascii=False)}\n---\n\n"
        )
        self.native_size = len(self.front.encode()) + self.body_size

    def check_body(self, test, text):
        """Every required card, complete and once, dependencies first."""
        test.assertTrue(text.startswith(HEADER))
        parts = re.split(
            r"^## ([a-z0-9-]+)\n\n", text[len(HEADER) :], flags=re.MULTILINE
        )
        test.assertEqual(parts[0], "")
        order = parts[1::2]
        test.assertEqual(len(order), len(set(order)), "duplicate section")
        test.assertEqual(set(order), self.closure)
        for key, content in zip(order, parts[2::2]):
            test.assertEqual(f"## {key}\n\n{content}", self.sections[key])
        position = {key: i for i, key in enumerate(order)}
        for parent, dep in self.edges:
            test.assertLess(position[dep], position[parent], (parent, dep))
        test.assertEqual(len(text.encode()), self.body_size)

    def check_native(self, test, document):
        test.assertTrue(document.startswith(self.front))
        self.check_body(test, document[len(self.front) :])
        test.assertEqual(len(document.encode()), self.native_size)


class Workspace(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.pack = self.root / "pack"
        self.pack.mkdir()

    def assert_blocked(self, code, out, err, expected=2):
        self.assertEqual(code, expected, err)
        self.assertEqual(out, b"", "a blocked command must not emit partial text")
        self.assertTrue(err.startswith(b"skillslice: "), err)


class SeededBudgetBoundaryTests(Workspace):
    def test_plan_render_export_explain_at_b_minus_1_b_b_plus_1(self):
        for seed in SEEDS:
            with self.subTest(seed=seed):
                cards, roots, description = random_case(seed)
                folder = self.pack / str(seed)
                folder.mkdir()
                write_pack(folder, cards, {"flow": (roots, description)})
                oracle = Oracle(cards, roots, "flow", description)
                self.check_body_commands(folder, oracle)
                self.check_native_commands(folder, oracle)

    def check_body_commands(self, folder, oracle):
        size = oracle.body_size
        base = ("--pack", folder)
        for budget in (size - 1, size, size + 1):
            fits = budget >= size
            code, out, err = run(*base, "plan", "--profile", "flow", "--budget", budget)
            if not fits:
                self.assert_blocked(code, out, err)
                code, out, err = run(
                    *base, "render", "--profile", "flow", "--budget", budget
                )
                self.assert_blocked(code, out, err)
            else:
                self.assertEqual(code, 0, err)
                report = json.loads(out)
                self.assertEqual(set(report["selected"]), oracle.closure)
                self.assertEqual(report["omitted"], [])
                self.assertEqual(report["spent"], size)
                self.assertEqual(report["unit"], "utf8_bytes")
                code, text, err = run(
                    *base, "render", "--profile", "flow", "--budget", budget
                )
                self.assertEqual(code, 0, err)
                oracle.check_body(self, text.decode("utf-8"))
                self.assertEqual(report["digest"], sha256(text).hexdigest())
                self.assertEqual(
                    report["selected"],
                    re.findall(r"^## ([a-z0-9-]+)$", text.decode(), flags=re.MULTILINE),
                )
            self.check_explain(base, oracle, budget, native=False)

    def check_native_commands(self, folder, oracle):
        size = oracle.native_size
        base = ("--pack", folder)
        outputs = set()
        for budget in (size - 1, size, size + 1):
            code, out, err = run(
                *base, "export", "--profile", "flow", "--budget", budget
            )
            target = folder / f"out-{budget}" / "skillslice-flow" / "SKILL.md"
            target.parent.mkdir(parents=True)
            written = run(
                *base,
                "export",
                "--profile",
                "flow",
                "--budget",
                budget,
                "--output",
                target,
            )
            if budget < size:
                self.assert_blocked(code, out, err)
                self.assert_blocked(*written)
                self.assertFalse(target.exists(), "no partial SKILL.md")
                self.assertEqual(list(target.parent.iterdir()), [])
            else:
                self.assertEqual(code, 0, err)
                self.assertEqual(written[0], 0, written[2])
                oracle.check_native(self, out.decode("utf-8"))
                self.assertEqual(target.read_bytes(), out)
                outputs.add(out)
                verified = run(
                    *base,
                    "verify-native",
                    "--profile",
                    "flow",
                    "--budget",
                    budget,
                    target,
                )
                self.assertEqual(verified[0], 0, verified[2])
                self.assertEqual(json.loads(verified[1])["status"], "current")
            self.check_explain(base, oracle, budget, native=True)
        self.assertEqual(len(outputs), 1, "B and B+1 must emit identical bytes")

    def check_explain(self, base, oracle, budget, *, native):
        size = oracle.native_size if native else oracle.body_size
        flags = ("--native",) if native else ()
        code, out, err = run(
            *base, "explain", "--profile", "flow", "--budget", budget, *flags
        )
        self.assertEqual(code, 0 if budget >= size else 1, err)
        report = json.loads(out)
        self.assertEqual(report["minimum_for_unchanged_profile"], size)
        self.assertEqual(report["short_by"], max(0, size - budget))
        self.assertEqual(report["fits"], budget >= size)
        self.assertEqual(report["format"], "native_file" if native else "context_body")
        self.assertEqual({row["id"] for row in report["required"]}, oracle.closure)
        edges = {
            (parent, row["id"])
            for row in report["required"]
            for parent in row["required_by"]
        }
        self.assertEqual(edges, oracle.edges)
        # Explain reports sizes and IDs, never the card text itself.
        for key in oracle.closure:
            self.assertNotIn(oracle.cards[key][1].strip().encode(), out)


class SeededVerifySuiteTests(Workspace):
    def test_current_drift_missing_and_budget_configuration(self):
        for seed in range(0, 40, 4):
            with self.subTest(seed=seed):
                cards, roots, description = random_case(seed)
                folder = self.root / f"case-{seed}"
                pack = folder / "pack"
                pack.mkdir(parents=True)
                write_pack(pack, cards, {"flow": (roots, description)})
                oracle = Oracle(cards, roots, "flow", description)
                self.check_suite(pack, folder, oracle)

    def check_suite(self, pack, folder, oracle):
        size = oracle.native_size
        target = folder / "skillslice-flow" / "SKILL.md"
        target.parent.mkdir()
        code, document, err = run(
            "--pack", pack, "export", "--profile", "flow", "--budget", size
        )
        self.assertEqual(code, 0, err)
        target.write_bytes(document)
        inventory = folder / "inventory.json"

        def suite(budget):
            entry = {
                "profile": "flow",
                "file": "skillslice-flow/SKILL.md",
                "budget": budget,
            }
            inventory.write_text(json.dumps({"version": 1, "exports": [entry]}))
            return run("--pack", pack, "verify-suite", inventory)

        for budget in (size, size + 1):
            code, out, err = suite(budget)
            self.assertEqual(code, 0, err)
            self.assertEqual(json.loads(out)["exports"][0]["status"], "current")
        # A budget below the exact native size is an inventory configuration
        # error (2), reported without a partial verdict.
        self.assert_blocked(*suite(size - 1))

        # Same byte length, one changed code point: drift, not configuration.
        text = document.decode()
        swapped = text.replace("ң", "ғ", 1) if "ң" in text else text + "x"
        target.write_bytes(swapped.encode())
        code, out, err = suite(size)
        self.assertEqual(code, 1, err)
        self.assertEqual(json.loads(out)["exports"][0]["status"], "stale")

        # Drop the final section: drift that names the missing card.
        last = re.findall(r"^## ([a-z0-9-]+)$", text, flags=re.MULTILINE)[-1]
        target.write_bytes(text.rsplit(f"## {last}\n", 1)[0].encode())
        code, out, err = suite(size)
        self.assertEqual(code, 1, err)
        row = json.loads(out)["exports"][0]
        self.assertEqual((row["status"], row["missing_sections"]), ("stale", [last]))

        # Change the deepest dependency in the *source*: the export is stale.
        target.write_bytes(document)
        deepest = min(oracle.closure)
        source = pack / f"{deepest}.md"
        original = source.read_bytes()
        source.write_bytes(original + "Ещё одно правило 🙂\n".encode())
        code, out, err = suite(size + 200)
        self.assertEqual(code, 1, err)
        self.assertEqual(json.loads(out)["exports"][0]["status"], "stale")
        source.write_bytes(original)

        target.unlink()
        code, out, err = suite(size)
        self.assertEqual(code, 1, err)
        row = json.loads(out)["exports"][0]
        self.assertEqual(row["status"], "missing")
        self.assertEqual(set(row["missing_sections"]), oracle.closure)


class GraphShapeTests(Workspace):
    def setUp(self):
        super().setUp()
        self.body = "Правило: қазақша 🙂\n"

    def profile(self, cards, roots):
        write_pack(
            self.pack,
            {k: (v, f"{k}: {self.body}") for k, v in cards.items()},
            {"flow": (roots, "Ромб 🇰🇿")},
        )

    def test_diamond_and_repeated_dependency_appear_once(self):
        cards = {"d": [], "b": ["d"], "c": ["d"], "a": ["b", "c"]}
        self.profile(cards, ["a", "d", "b"])
        oracle = Oracle(
            {k: (v, f"{k}: {self.body}") for k, v in cards.items()},
            ["a"],
            "flow",
            "Ромб 🇰🇿",
        )
        code, text, err = run(
            "--pack",
            self.pack,
            "render",
            "--profile",
            "flow",
            "--budget",
            oracle.body_size,
        )
        self.assertEqual(code, 0, err)
        oracle.check_body(self, text.decode())

    def test_transitive_chain_is_complete(self):
        cards = {"e": [], "d": ["e"], "c": ["d"], "b": ["c"], "a": ["b"]}
        self.profile(cards, ["a"])
        code, out, err = run(
            "--pack", self.pack, "plan", "--profile", "flow", "--budget", 10_000
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["selected"], ["e", "d", "c", "b", "a"])

    def test_cycles_and_unknown_cards_block_every_command(self):
        broken = {
            "cycle": {"a": ["b"], "b": ["a"]},
            "self-loop": {"a": ["a"]},
            "unknown dependency": {"a": ["ghost"]},
            "repeated edge": {"b": [], "a": ["b", "b"]},
        }
        for label, cards in broken.items():
            with self.subTest(label):
                for item in self.pack.iterdir():
                    item.unlink()
                self.profile(cards, ["a"])
                self.assert_all_commands_blocked()

    def test_profile_naming_unknown_card_is_rejected(self):
        self.profile({"a": []}, ["a"])
        (self.pack / "profiles.json").write_text(
            json.dumps({"flow": {"skills": ["a", "ghost"]}})
        )
        self.assert_all_commands_blocked()

    def test_missing_card_file_blocks_output(self):
        self.profile({"b": [], "a": ["b"]}, ["a"])
        (self.pack / "b.md").unlink()
        self.assert_all_commands_blocked(load_ok=True)

    def assert_all_commands_blocked(self, load_ok=False):
        target = self.root / "skillslice-flow" / "SKILL.md"
        target.parent.mkdir(exist_ok=True)
        inventory = self.root / "inventory.json"
        inventory.write_text(
            json.dumps(
                {
                    "version": 1,
                    "exports": [
                        {
                            "profile": "flow",
                            "file": "skillslice-flow/SKILL.md",
                            "budget": 30000,
                        }
                    ],
                }
            )
        )
        commands = [
            ("plan", "--profile", "flow", "--budget", 30000),
            ("render", "--profile", "flow", "--budget", 30000),
            ("export", "--profile", "flow", "--budget", 30000),
            ("export", "--profile", "flow", "--budget", 30000, "--output", target),
            ("explain", "--profile", "flow", "--budget", 30000),
            ("explain", "--profile", "flow", "--budget", 30000, "--native"),
            ("verify-native", "--profile", "flow", "--budget", 30000, target),
            ("verify-suite", inventory),
            ("audit",),
        ]
        for command in commands:
            with self.subTest(command=command[0]):
                self.assert_blocked(*run("--pack", self.pack, *command))
        self.assertFalse(target.exists())
        if not load_ok:
            self.assert_blocked(*run("--pack", self.pack, "list"))


class ExitCodeContractTests(Workspace):
    """1 means the artifact drifted; 2 means the request or inputs are invalid."""

    def setUp(self):
        super().setUp()
        write_pack(self.pack, {"a": ([], "Правило 🙂\n")}, {"flow": (["a"], "d")})
        self.target = self.root / "skillslice-flow" / "SKILL.md"
        self.target.parent.mkdir()
        code, self.document, err = run(
            "--pack", self.pack, "export", "--profile", "flow", "--budget", 1000
        )
        self.assertEqual(code, 0, err)
        self.inventory = self.root / "inventory.json"
        self.inventory.write_text(
            json.dumps(
                {
                    "version": 1,
                    "exports": [
                        {
                            "profile": "flow",
                            "file": "skillslice-flow/SKILL.md",
                            "budget": 1000,
                        },
                    ],
                }
            )
        )

    def native(self, path=None):
        return run(
            "--pack",
            self.pack,
            "verify-native",
            "--profile",
            "flow",
            "--budget",
            1000,
            path or self.target,
        )

    def suite(self):
        return run("--pack", self.pack, "verify-suite", self.inventory)

    def test_verify_native_reports_missing_artifact_as_drift(self):
        code, out, err = self.native()
        self.assertEqual(code, 1, err)
        self.assertEqual(json.loads(out)["status"], "missing")

    def test_undecodable_or_oversized_artifact_is_drift_not_configuration(self):
        for label, payload in {
            "invalid utf-8": self.document + b"\xff\xfe",
            "over 32 KiB": self.document + b"x" * 40_000,
            "empty": b"",
        }.items():
            with self.subTest(label):
                self.target.write_bytes(payload)
                code, out, err = self.native()
                self.assertEqual(code, 1, err)
                self.assertEqual(json.loads(out)["status"], "stale")
                code, out, err = self.suite()
                self.assertEqual(code, 1, err)
                self.assertEqual(json.loads(out)["exports"][0]["status"], "stale")
                self.assertEqual(self.target.read_bytes(), payload, "read-only")

    def test_configuration_errors_return_2(self):
        self.target.write_bytes(self.document)
        cases = {
            "budget zero": ("plan", "--profile", "flow", "--budget", 0),
            "budget too large": ("explain", "--profile", "flow", "--budget", 1_000_001),
            "unknown profile": ("export", "--profile", "nope", "--budget", 1000),
            "missing budget": ("export", "--profile", "flow"),
            "wrong directory": (
                "verify-native",
                "--profile",
                "flow",
                "--budget",
                1000,
                self.root / "SKILL.md",
            ),
        }
        for label, command in cases.items():
            with self.subTest(label):
                code, out, err = run("--pack", self.pack, *command)
                self.assertEqual(code, 2, err)
                self.assertEqual(out, b"")
        for label, document in {
            "not json": "{",
            "wrong version": {"version": 2, "exports": []},
            "budget out of range": {
                "version": 1,
                "exports": [
                    {
                        "profile": "flow",
                        "file": "skillslice-flow/SKILL.md",
                        "budget": 32769,
                    }
                ],
            },
            "traversal": {
                "version": 1,
                "exports": [
                    {
                        "profile": "flow",
                        "file": "../skillslice-flow/SKILL.md",
                        "budget": 1000,
                    }
                ],
            },
        }.items():
            with self.subTest(label):
                text = document if isinstance(document, str) else json.dumps(document)
                self.inventory.write_text(text)
                self.assert_blocked(*self.suite())
        self.assertEqual(self.target.read_bytes(), self.document)

    @unittest.skipUnless(sys.platform.startswith("linux"), "needs RLIMIT_FSIZE")
    def test_interrupted_write_leaves_no_truncated_skill(self):
        import resource

        def limit():  # Python ignores SIGXFSZ, so the write fails with EFBIG.
            resource.setrlimit(resource.RLIMIT_FSIZE, (1024, 1024))

        code, document, _ = run(
            "export", "--profile", "postgres-migration", "--budget", 2800
        )
        self.assertEqual(code, 0)
        self.assertGreater(len(document), 1024)
        target = self.root / "skillslice-postgres-migration" / "SKILL.md"
        target.parent.mkdir()
        command = [
            sys.executable,
            "-m",
            "skillslice.cli",
            "export",
            "--profile",
            "postgres-migration",
            "--budget",
            "2800",
            "--output",
            str(target),
        ]
        failed = subprocess.run(
            command,
            capture_output=True,
            preexec_fn=limit,
            check=False,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        self.assertEqual(failed.returncode, 2, failed.stderr)
        self.assertEqual(list(target.parent.iterdir()), [], "no partial artifact")
        retried = subprocess.run(command, capture_output=True, check=False)
        self.assertEqual(retried.returncode, 0, retried.stderr)
        self.assertEqual(target.read_bytes(), document)


if __name__ == "__main__":
    unittest.main()
