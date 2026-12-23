"""Show that token budgets are checked on the whole text, not summed parts.

    python -m pip install '.[tokens]'
    python scripts/token_boundary_demo.py

Builds two tiny synthetic tokenizer.json files and a two-card pack in a
temporary directory, then calls the installed ``skillslice`` CLI. Nothing is
downloaded and no model or provider API is called.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    from tokenizers import Regex, Tokenizer, models, pre_tokenizers
except ImportError:
    sys.exit("Install the optional extra first: python -m pip install '.[tokens]'")

HEADER = "# SkillSlice context\n\n"
# One token per regex match; "\n#" steals the first "#" of the next heading.
SPLIT_HEADINGS = r"\n#|## [a-z]|[\s\S]"
# The front matter and context header become one token only when adjacent.
MERGE_FRONT = (
    r"---\nname: [^\n]*\ndescription: [^\n]*\n---\n\n# SkillSlice context\n\n|[\s\S]"
)


def tokenizer(pattern, path):
    t = Tokenizer(models.WordLevel({"[UNK]": 0}, unk_token="[UNK]"))
    t.pre_tokenizer = pre_tokenizers.Split(Regex(pattern), "isolated")
    t.save(str(path))
    return lambda text: len(t.encode(text, add_special_tokens=False).ids)


def cli(pack, command, budget, tokenizer, *flags):
    got = subprocess.run(
        [
            sys.executable,
            "-m",
            "skillslice.cli",
            "--pack",
            str(pack),
            command,
            "--profile",
            "flow",
            "--budget",
            str(budget),
            "--tokenizer",
            str(tokenizer),
            *flags,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    return got.returncode, got.stdout


def write_pack(pack):
    pack.mkdir()
    rows = [
        {"id": "b", "tags": ["demo"], "requires": []},
        {"id": "a", "tags": ["demo"], "requires": ["b"]},
    ]
    (pack / "pack.json").write_text(json.dumps(rows))
    profiles = {"flow": {"skills": ["a"], "description": "Демо 🙂"}}
    (pack / "profiles.json").write_text(json.dumps(profiles))
    (pack / "b.md").write_text("Тест 🙂\n", encoding="utf-8")
    (pack / "a.md").write_text("Ереже\n", encoding="utf-8")


def main():
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        pack = root / "pack"
        write_pack(pack)

        split = root / "split.json"
        count = tokenizer(SPLIT_HEADINGS, split)
        parts = [HEADER, "## b\n\nТест 🙂\n\n", "## a\n\nЕреже\n\n"]
        total = sum(map(count, parts))
        whole = count("".join(parts))
        print("1. Plan body, tokenizer split.json")
        print(
            f"   parts {[count(p) for p in parts]} sum {total}"
            f" | whole text, one encoding: {whole}"
        )
        for budget in (total, whole - 1, whole):
            code, out = cli(pack, "plan", budget, split)
            got = (
                f"spent {json.loads(out)['spent']}"
                if code == 0
                else "blocked, no output"
            )
            print(f"   plan --budget {budget}: exit {code}, {got}")

        merge = root / "merge.json"
        count = tokenizer(MERGE_FRONT, merge)
        body = json.loads(cli(pack, "plan", 1000, merge)[1])["spent"]
        report = json.loads(cli(pack, "explain", 1000, merge, "--native")[1])
        need = report["minimum_for_unchanged_profile"]
        print("2. Native SKILL.md, tokenizer merge.json")
        print(f"   body alone {body} tokens | whole SKILL.md {need} tokens")
        for budget in (need - 1, need):
            code, out = cli(pack, "export", budget, merge)
            got = f"{count(out)} tokens written" if code == 0 else "blocked, no output"
            print(f"   export --budget {budget}: exit {code}, {got}")


if __name__ == "__main__":
    main()
