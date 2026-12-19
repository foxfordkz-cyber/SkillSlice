"""Token budgets with a real local tokenizer.json, checked from the outside.

Token counts are not additive: the count of a whole text can be larger or
smaller than the sum of its parts. The oracle therefore encodes the complete
final text once with the ``tokenizers`` library and never asks the planner
for a size. Every command is driven through ``skillslice.cli.main``.

All tokenizers are built here from synthetic strings: a byte-level BPE trained
on seeded text, a hand-written BPE, and WordLevel tokenizers whose regex
pre-tokenizer makes one token per match. Nothing is downloaded.
"""

import json
import sys
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from unittest import mock

try:
    from test_budget_contract import HEADER, Oracle, random_case, run, write_pack
except ImportError:  # python -m unittest tests.test_token_budget
    from tests.test_budget_contract import (
        HEADER,
        Oracle,
        random_case,
        run,
        write_pack,
    )

try:
    from tokenizers import Regex, Tokenizer, decoders, models, pre_tokenizers, trainers
except ImportError:
    Tokenizer = None

needs_tokenizers = unittest.skipIf(
    Tokenizer is None, "optional tokenizers dependency not installed"
)
SEEDS = range(16)
# One token per regex match. "\n#" steals the first "#" of a section heading,
# so the next "## x" no longer matches: the whole costs more than its parts.
SUPERADDITIVE = r"\n#|## [a-z]|[\s\S]"
# Pieces that span the boundary between two sections: the whole costs less.
SUBADDITIVE = r"\n\n## card-|context\n\n|миграция|қазақша|🙂|[\s\S]"
# The front matter and the context header merge into one token only when
# they are adjacent, so a SKILL.md costs fewer tokens than its body alone.
FRONT_MERGE = (
    r"---\nname: [^\n]*\ndescription: [^\n]*\n---\n\n# SkillSlice context\n\n|[\s\S]"
)


def regex_tokenizer(pattern):
    tokenizer = Tokenizer(models.WordLevel({"[UNK]": 0}, unk_token="[UNK]"))
    tokenizer.pre_tokenizer = pre_tokenizers.Split(Regex(pattern), "isolated")
    return tokenizer


def bpe_tokenizer(merges):
    """Byte-level BPE without pre-splitting, from explicit merges."""
    alphabet = pre_tokenizers.ByteLevel.alphabet()
    vocab = {ch: i for i, ch in enumerate(sorted(alphabet))}
    pairs = []
    for left, right in merges:
        a, b = (byte_level(x) for x in (left, right))
        vocab.setdefault(a + b, len(vocab))
        pairs.append((a, b))
    tokenizer = Tokenizer(models.BPE(vocab=vocab, merges=pairs))
    tokenizer.pre_tokenizer = pre_tokenizers.ByteLevel(
        add_prefix_space=False, use_regex=False
    )
    tokenizer.decoder = decoders.ByteLevel()
    return tokenizer


def byte_level(text):
    """Map text to the byte-level alphabet the BPE vocabulary uses."""
    splitter = pre_tokenizers.ByteLevel(add_prefix_space=False, use_regex=False)
    return splitter.pre_tokenize_str(text)[0][0]


def trained_bpe():
    """A tiny BPE trained on seeded synthetic packs; merges cross newlines."""
    corpus = []
    for seed in range(40):
        cards, _, description = random_case(seed)
        corpus.append(description)
        # Whole documents, so merges also span section boundaries.
        corpus.append(
            HEADER + "".join(f"## {k}\n\n{v[1].rstrip()}\n\n" for k, v in cards.items())
        )
    tokenizer = Tokenizer(models.BPE())
    tokenizer.pre_tokenizer = pre_tokenizers.ByteLevel(
        add_prefix_space=False, use_regex=False
    )
    tokenizer.decoder = decoders.ByteLevel()
    trainer = trainers.BpeTrainer(
        vocab_size=400,
        initial_alphabet=pre_tokenizers.ByteLevel.alphabet(),
        show_progress=False,
    )
    tokenizer.train_from_iterator(corpus, trainer=trainer)
    return tokenizer


def trun(base, *command):
    """Run a subcommand on (pack, tokenizer); --tokenizer is a subcommand option."""
    pack, tokenizer = base
    return run("--pack", pack, *command, "--tokenizer", tokenizer)


def save(tokenizer, path):
    # Truncation and padding stored in a file must not shorten the count.
    tokenizer.enable_truncation(max_length=2)
    tokenizer.enable_padding(length=4096)
    tokenizer.save(str(path))
    return path


def tokens(path, text):
    """Reference: one untruncated encoding of the complete final text."""
    tokenizer = Tokenizer.from_file(str(path))
    tokenizer.no_truncation()
    tokenizer.no_padding()
    return len(tokenizer.encode(text, add_special_tokens=False).ids)


class TokenWorkspace(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def assert_blocked(self, code, out, err):
        self.assertEqual(code, 2, err)
        self.assertEqual(out, b"", "a blocked command must not emit partial text")
        self.assertTrue(err.startswith(b"skillslice: "), err)


@needs_tokenizers
class SeededTokenBoundaryTests(TokenWorkspace):
    def test_every_token_command_at_t_minus_1_t_t_plus_1(self):
        fixtures = {
            "trained-bpe": trained_bpe(),
            "superadditive": regex_tokenizer(SUPERADDITIVE),
            "subadditive": regex_tokenizer(SUBADDITIVE),
            "front-merge": regex_tokenizer(FRONT_MERGE),
        }
        differences = {}
        for label, tokenizer in fixtures.items():
            path = save(tokenizer, self.root / f"{label}.json")
            for seed in SEEDS:
                with self.subTest(tokenizer=label, seed=seed):
                    cards, roots, description = random_case(seed)
                    folder = self.root / label / str(seed)
                    folder.mkdir(parents=True)
                    write_pack(folder, cards, {"flow": (roots, description)})
                    oracle = Oracle(cards, roots, "flow", description)
                    gap = self.check_case(folder, path, oracle)
                    differences.setdefault(label, set()).add(gap)
        # The fixtures really are non-additive inside the delivered format.
        self.assertTrue(any(g > 0 for g in differences["superadditive"]))
        self.assertTrue(any(g < 0 for g in differences["subadditive"]))
        self.assertTrue(any(g != 0 for g in differences["trained-bpe"]))

    def check_case(self, folder, tokenizer, oracle):
        base = (folder, tokenizer)
        profile = ("--profile", "flow")
        code, text, err = trun(base, "render", *profile, "--budget", 1_000_000)
        self.assertEqual(code, 0, err)
        body = text.decode("utf-8")
        oracle.check_body(self, body)  # complete, once, dependencies first
        size = tokens(tokenizer, body)
        parts = [HEADER, *(oracle.sections[k] for k in oracle.closure)]
        gap = size - sum(tokens(tokenizer, part) for part in parts)

        for budget in (size - 1, size, size + 1):
            if budget < 1:
                continue
            got = trun(base, "plan", *profile, "--budget", budget)
            rendered = trun(base, "render", *profile, "--budget", budget)
            compared = trun(base, "compare", *profile, "--budget", budget)
            if budget < size:
                for result in (got, rendered, compared):
                    self.assert_blocked(*result)
            else:
                report = json.loads(got[1])
                self.assertEqual(report["spent"], size)
                self.assertEqual(report["unit"], "local_tokenizer_tokens")
                self.assertEqual(set(report["selected"]), oracle.closure)
                self.assertEqual(report["omitted"], [])
                self.assertEqual(rendered[1], text)
                self.assertEqual(report["digest"], sha256(text).hexdigest())
                self.assertEqual(json.loads(compared[1])["spent"], size)
            self.check_explain(base, budget, size, native=False)

        code, document, err = trun(base, "export", *profile, "--budget", 1_000_000)
        self.assertEqual(code, 0, err)
        oracle.check_native(self, document.decode("utf-8"))
        native = tokens(tokenizer, document.decode("utf-8"))
        for budget in (native - 1, native, native + 1):
            if budget < 1:
                continue
            target = folder / f"out-{budget}" / "skillslice-flow" / "SKILL.md"
            target.parent.mkdir(parents=True)
            exported = trun(base, "export", *profile, "--budget", budget)
            written = trun(
                base, "export", *profile, "--budget", budget, "--output", target
            )
            if budget < native:
                self.assert_blocked(*exported)
                self.assert_blocked(*written)
                self.assertEqual(list(target.parent.iterdir()), [])
            else:
                self.assertEqual(exported[0], 0, exported[2])
                self.assertEqual(written[0], 0, written[2])
                self.assertEqual(exported[1], document)
                self.assertEqual(target.read_bytes(), document)
                code, out, err = trun(
                    base, "verify-native", *profile, "--budget", budget, target
                )
                self.assertEqual(code, 0, err)
                self.assertEqual(
                    json.loads(out)["budget_unit"], "local_tokenizer_tokens"
                )
            self.check_explain(base, budget, native, native=True)
        return gap

    def check_explain(self, base, budget, size, *, native):
        flags = ("--native",) if native else ()
        code, out, err = trun(
            base, "explain", "--profile", "flow", "--budget", budget, *flags
        )
        self.assertEqual(code, 0 if budget >= size else 1, err)
        report = json.loads(out)
        self.assertEqual(report["unit"], "local_tokenizer_tokens")
        self.assertEqual(report["minimum_for_unchanged_profile"], size)
        self.assertEqual(report["short_by"], max(0, size - budget))
        self.assertEqual(report["fits"], budget >= size)


@needs_tokenizers
class NonAdditiveCountTests(TokenWorkspace):
    def test_hand_written_bpe_counterexample(self):
        path = save(
            bpe_tokenizer([("a", "b"), ("b", "c"), ("bc", "d")]), self.root / "t.json"
        )
        self.assertEqual((tokens(path, "a"), tokens(path, "bcd")), (1, 1))
        self.assertEqual(tokens(path, "abcd"), 3, "1 + 1 != 3")

    def test_planner_does_not_add_section_counts(self):
        path = save(regex_tokenizer(SUPERADDITIVE), self.root / "t.json")
        pack = self.root / "pack"
        pack.mkdir()
        cards = {"b": ([], "Тест 🙂\n"), "a": (["b"], "Ереже\n")}
        write_pack(pack, cards, {"flow": (["a"], "Ромб")})
        base = (pack, path)
        code, text, err = trun(base, "render", "--profile", "flow", "--budget", 9999)
        self.assertEqual(code, 0, err)
        oracle = Oracle(cards, ["a"], "flow", "Ромб")
        parts = sum(tokens(path, p) for p in (HEADER, *oracle.sections.values()))
        whole = tokens(path, text.decode())
        self.assertGreater(whole, parts)
        # A planner that added part counts would accept this and overflow.
        self.assert_blocked(*trun(base, "plan", "--profile", "flow", "--budget", parts))
        self.assert_blocked(
            *trun(base, "render", "--profile", "flow", "--budget", whole - 1)
        )
        code, out, err = trun(base, "plan", "--profile", "flow", "--budget", whole)
        self.assertEqual((code, json.loads(out)["spent"]), (0, whole), err)

    def test_native_budget_counts_the_delivered_document_only(self):
        # Regression: export used to require the body alone to fit as well.
        # Here the SKILL.md costs fewer tokens than its body, so explain
        # reported a minimum at which export and verify-native refused.
        path = save(regex_tokenizer(FRONT_MERGE), self.root / "t.json")
        pack = self.root / "pack"
        pack.mkdir()
        write_pack(pack, {"a": ([], "rule\n")}, {"flow": (["a"], "d")})
        base = (pack, path)
        code, out, err = trun(
            base, "explain", "--profile", "flow", "--native", "--budget", 1000
        )
        need = json.loads(out)["minimum_for_unchanged_profile"]
        body = json.loads(trun(base, "plan", "--profile", "flow", "--budget", 1000)[1])
        self.assertLess(need, body["spent"])
        code, document, err = trun(
            base, "export", "--profile", "flow", "--budget", need
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(tokens(path, document.decode()), need)
        target = self.root / "skillslice-flow" / "SKILL.md"
        target.parent.mkdir()
        target.write_bytes(document)
        code, out, err = trun(
            base, "verify-native", "--profile", "flow", "--budget", need, target
        )
        self.assertEqual((code, json.loads(out)["status"]), (0, "current"), err)
        self.assert_blocked(
            *trun(base, "export", "--profile", "flow", "--budget", need - 1)
        )

    def test_trained_tokenizer_is_reproducible(self):
        self.assertEqual(trained_bpe().to_str(), trained_bpe().to_str())


@needs_tokenizers
class TokenFormatEdgeTests(TokenWorkspace):
    def setUp(self):
        super().setUp()
        self.tokenizer = save(trained_bpe(), self.root / "t.json")
        self.pack = self.root / "pack"
        self.pack.mkdir()

    def exact(self, cards, roots, description):
        write_pack(self.pack, cards, {"flow": (roots, description)})
        base = (self.pack, self.tokenizer)
        code, document, err = trun(
            base, "export", "--profile", "flow", "--budget", 1_000_000
        )
        self.assertEqual(code, 0, err)
        need = tokens(self.tokenizer, document.decode())
        self.assertEqual(
            trun(base, "export", "--profile", "flow", "--budget", need)[1], document
        )
        self.assert_blocked(
            *trun(base, "export", "--profile", "flow", "--budget", need - 1)
        )
        return document.decode()

    def test_newlines_blank_lines_and_crlf(self):
        cards = {
            "b": ([], "строка\r\nқазақша\r\n\r\n"),
            "a": (["b"], "\n\nбос жол\n\n\n\nсоңы 🙂\t\n\n"),
        }
        document = self.exact(cards, ["a"], "Жол 🙂")
        self.assertIn("строка\r\nқазақша\n\n## a", document)
        self.assertIn("## a\n\n\n\nбос жол\n\n\n\nсоңы 🙂\n\n", document)

    def test_empty_description_uses_default_metadata(self):
        document = self.exact({"a": ([], "Ереже\n")}, ["a"], "")
        self.assertIn(
            'description: "Load the required flow workflow cards together."', document
        )

    def test_whitespace_only_card_is_refused(self):
        write_pack(
            self.pack,
            {"b": ([], " \n\t\n"), "a": (["b"], "x\n")},
            {"flow": (["a"], "d")},
        )
        target = self.root / "skillslice-flow" / "SKILL.md"
        target.parent.mkdir()
        for command in (
            ("plan",),
            ("export",),
            ("export", "--output", target),
            ("explain", "--native"),
        ):
            with self.subTest(command=command):
                self.assert_blocked(
                    *trun(
                        (self.pack, self.tokenizer),
                        command[0],
                        "--profile",
                        "flow",
                        "--budget",
                        1000,
                        *command[1:],
                    )
                )
        self.assertFalse(target.exists())


class TokenizerInputTests(TokenWorkspace):
    """Bad tokenizer input is configuration (2), with no output and no file."""

    def setUp(self):
        super().setUp()
        self.target = self.root / "skillslice-postgres-migration" / "SKILL.md"
        self.target.parent.mkdir()

    def commands(self, tokenizer):
        profile = ("--profile", "postgres-migration", "--budget", 2800)
        flag = ("--tokenizer", tokenizer)
        return {
            "plan": ("plan", *profile, *flag),
            "render": ("render", *profile, *flag),
            "compare": ("compare", *profile, *flag),
            "export": ("export", *profile, *flag),
            "export --output": ("export", *profile, *flag, "--output", self.target),
            "explain": ("explain", *profile, *flag),
            "explain --native": ("explain", *profile, "--native", *flag),
            "verify-native": ("verify-native", *profile, *flag, self.target),
        }

    def assert_rejected(self, tokenizer, hint=b""):
        for label, command in self.commands(tokenizer).items():
            with self.subTest(command=label):
                code, out, err = run(*command)
                self.assert_blocked(code, out, err)
                self.assertIn(hint, err)
        self.assertFalse(self.target.exists())

    @needs_tokenizers
    def test_broken_missing_or_wrong_tokenizer_files(self):
        broken = {
            "invalid json": b"{",
            "empty file": b"",
            "json but not a tokenizer": b'{"version": "1.0"}',
            "binary": bytes(range(256)),
        }
        for label, payload in broken.items():
            with self.subTest(label):
                path = self.root / f"{label}.json"
                path.write_bytes(payload)
                self.assert_rejected(path)
        self.assert_rejected(self.root / "missing.json")
        self.assert_rejected(self.root)

    def test_without_tokens_extra(self):
        path = self.root / "tokenizer.json"
        path.write_text("{}")
        with mock.patch.dict(sys.modules, {"tokenizers": None}):
            self.assert_rejected(path, hint=b"skillslice[tokens]")
            # Byte budgets need no optional dependency.
            code, out, err = run(
                "plan", "--profile", "postgres-migration", "--budget", 2800
            )
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["unit"], "utf8_bytes")

    def test_verify_suite_has_no_token_mode(self):
        code, out, _ = run(
            "verify-suite", "skillslice.verify.json", "--tokenizer", "tokenizer.json"
        )
        self.assertEqual((code, out), (2, b""))


if __name__ == "__main__":
    unittest.main()
