"""One-command offline review of the all-or-nothing budget contract.

    python scripts/reviewer_check.py [--wheel dist/skillslice-*.whl] [--keep]

1. Builds a wheel from this checkout (or uses --wheel) and installs it with
   --no-index into a fresh virtual environment in a temporary directory
   outside the repository.
2. Runs the unit tests against that installed wheel, not the source tree.
3. Copies the checked-in inventory and native skills into the temporary
   directory and, from there, checks postgres-migration: a passing
   verify-suite, an exact B-1 / B budget boundary for explain and export
   (no file on failure), an intentional edit of the temporary copy that is
   reported as drift (exit 1), a missing file (exit 1) and a broken
   inventory (exit 2).
4. Confirms the repository's own files were not modified.

SkillSlice itself makes no network calls and no model calls. Building the
wheel uses the local setuptools when it is 77 or newer; otherwise pip's
isolated build may fetch setuptools from your package index. Pass --wheel
with a prebuilt wheel for a run that needs no index at all. This measures
format, size and drift only: it says nothing about the quality of answers a
model gives with the exported skill.
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILE = "postgres-migration"
SKILL = f"integrations/backend/skillslice-{PROFILE}/SKILL.md"
DRIFT_CARD = "ddl-locks"


class CheckFailed(Exception):
    pass


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tracked_files():
    inventory = json.loads((ROOT / "skillslice.verify.json").read_text())
    return ["skillslice.verify.json", *(row["file"] for row in inventory["exports"])]


def local_setuptools_ok():
    from importlib.metadata import PackageNotFoundError, version

    try:
        return int(version("setuptools").split(".")[0]) >= 77
    except (PackageNotFoundError, ValueError):
        return False


class Runner:
    def __init__(self, work, bin_dir):
        self.work = work
        self.bin = bin_dir
        self.steps = []
        self.env = {
            k: v for k, v in os.environ.items() if k not in {"PYTHONPATH", "PYTHONHOME"}
        }
        self.env["PYTHONNOUSERSITE"] = "1"
        self.env["PYTHONDONTWRITEBYTECODE"] = "1"

    def skillslice(self, label, *args, expect):
        exe = self.bin / ("skillslice.exe" if os.name == "nt" else "skillslice")
        got = subprocess.run(
            [str(exe), *map(str, args)],
            cwd=self.work,
            env=self.env,
            capture_output=True,
            check=False,
        )
        ok = got.returncode == expect
        self.steps.append({"step": label, "exit": got.returncode, "expected": expect})
        print(
            f"{'ok  ' if ok else 'FAIL'} exit {got.returncode} (want {expect})  {label}"
        )
        if not ok:
            sys.stderr.write(got.stderr.decode("utf-8", "replace"))
            raise CheckFailed(label)
        return got

    def expect(self, condition, label):
        print(f"{'ok  ' if condition else 'FAIL'} {label}")
        self.steps.append({"step": label, "ok": bool(condition)})
        if not condition:
            raise CheckFailed(label)


def build(temp, wheel):
    if wheel:
        return Path(wheel).resolve()
    dist = temp / "dist"
    command = [sys.executable, "-m", "pip", "wheel", "--no-deps", "-q", "-w", str(dist)]
    if local_setuptools_ok():
        command.append("--no-build-isolation")
    else:
        print("note: local setuptools < 77, pip may fetch it for an isolated build")
    # Build from a clean copy so stale build/ or egg-info folders cannot leak in.
    source = temp / "source"
    shutil.copytree(
        ROOT,
        source,
        ignore=shutil.ignore_patterns(
            ".git", "build", "dist", "*.egg-info", "__pycache__", ".venv"
        ),
    )
    subprocess.run([*command, str(source)], check=True)
    (found,) = dist.glob("skillslice-*.whl")
    return found


def scenario(run, work):
    inventory = work / "skillslice.verify.json"
    copy = work / SKILL

    run.skillslice("audit bundled backend pack", "audit", expect=0)
    got = run.skillslice(
        "verify-suite on untouched copies", "verify-suite", inventory, expect=0
    )
    report = json.loads(got.stdout)
    run.expect(
        {row["status"] for row in report["exports"]} == {"current"},
        f"all {report['checked']} exports current",
    )

    got = run.skillslice(
        "explain --native (exact size of the full SKILL.md)",
        "explain",
        "--profile",
        PROFILE,
        "--native",
        "--budget",
        2800,
        expect=0,
    )
    size = json.loads(got.stdout)["minimum_for_unchanged_profile"]
    run.expect(
        size == len(copy.read_bytes()), f"B = {size} UTF-8 bytes = committed file size"
    )
    got = run.skillslice(
        f"explain at B-1 = {size - 1} is blocked",
        "explain",
        "--profile",
        PROFILE,
        "--native",
        "--budget",
        size - 1,
        expect=1,
    )
    run.expect(json.loads(got.stdout)["short_by"] == 1, "explain reports short_by = 1")
    run.expect(b"## " not in got.stdout, "explain prints no card text")

    target = work / "fresh" / f"skillslice-{PROFILE}" / "SKILL.md"
    target.parent.mkdir(parents=True)
    got = run.skillslice(
        f"export at B-1 = {size - 1} fails",
        "export",
        "--profile",
        PROFILE,
        "--budget",
        size - 1,
        "--output",
        target,
        expect=2,
    )
    run.expect(
        not any(target.parent.iterdir()), "no partial SKILL.md after the failure"
    )
    run.skillslice(
        f"export at B = {size}",
        "export",
        "--profile",
        PROFILE,
        "--budget",
        size,
        "--output",
        target,
        expect=0,
    )
    run.expect(
        target.read_bytes() == copy.read_bytes(), "fresh export equals committed skill"
    )
    run.skillslice(
        "verify-native on the fresh export",
        "verify-native",
        "--profile",
        PROFILE,
        "--budget",
        size,
        target,
        expect=0,
    )

    original = copy.read_bytes()
    text = original.decode("utf-8")
    start = text.index(f"## {DRIFT_CARD}\n")
    end = text.index("\n## ", start + 1) + 1
    copy.write_bytes((text[:start] + text[end:]).encode("utf-8"))
    got = run.skillslice(
        f"verify-suite after deleting '{DRIFT_CARD}' from the temporary copy",
        "verify-suite",
        inventory,
        expect=1,
    )
    rows = {row["profile"]: row for row in json.loads(got.stdout)["exports"]}
    run.expect(
        rows[PROFILE]["status"] == "stale"
        and rows[PROFILE]["missing_sections"] == [DRIFT_CARD],
        f"drift reported: stale, missing_sections = ['{DRIFT_CARD}']",
    )
    run.expect(
        all(r["status"] == "current" for p, r in rows.items() if p != PROFILE),
        "other exports still reported current",
    )
    run.expect(
        copy.read_bytes() != original, "verify-suite left the edited copy untouched"
    )

    # Flip the case of one letter inside the card body: same size, new bytes.
    at = text.index(f"## {DRIFT_CARD}\n\n") + len(f"## {DRIFT_CARD}\n\n")
    edited = text[:at] + text[at].swapcase() + text[at + 1 :]
    run.expect(
        edited != text and len(edited) == len(text), "one-character edit prepared"
    )
    copy.write_bytes(edited.encode("utf-8"))
    run.skillslice(
        "verify-suite after a one-character edit", "verify-suite", inventory, expect=1
    )

    copy.unlink()
    got = run.skillslice(
        "verify-suite with the copy deleted", "verify-suite", inventory, expect=1
    )
    rows = {row["profile"]: row for row in json.loads(got.stdout)["exports"]}
    run.expect(rows[PROFILE]["status"] == "missing", "missing file reported as missing")
    copy.write_bytes(original)

    broken = work / "broken.json"
    broken.write_text(
        json.dumps(
            {
                "version": 1,
                "exports": [
                    {"profile": PROFILE, "file": "../outside/SKILL.md", "budget": 2800}
                ],
            }
        )
    )
    got = run.skillslice(
        "verify-suite with a traversal path in the inventory",
        "verify-suite",
        broken,
        expect=2,
    )
    run.expect(got.stdout == b"", "configuration error prints no partial report")
    broken.write_text(
        json.dumps(
            {
                "version": 1,
                "exports": [{"profile": PROFILE, "file": SKILL, "budget": size - 1}],
            }
        )
    )
    run.skillslice(
        "verify-suite with an inventory budget of B-1", "verify-suite", broken, expect=2
    )


def check_dependencies(run, wheel):
    with zipfile.ZipFile(wheel) as archive:
        (meta,) = [n for n in archive.namelist() if n.endswith(".dist-info/METADATA")]
        lines = archive.read(meta).decode("utf-8").splitlines()
    requires = [x for x in lines if x.startswith("Requires-Dist:")]
    run.expect(
        all("extra ==" in x for x in requires),
        f"wheel has no mandatory dependency ({len(requires)} requirements, all behind extras)",
    )


def tokens_check(run, python, work, *, with_tokens):
    tokenizer = work / "tokenizer.json"
    tokenizer.write_text("{}")
    got = subprocess.run(
        [str(python), "-c", "import tokenizers"],
        env=run.env,
        capture_output=True,
        check=False,
    )
    run.expect(
        (got.returncode == 0) == with_tokens,
        f"tokenizers {'installed' if with_tokens else 'absent'} in the venv",
    )
    if not with_tokens:
        got = run.skillslice(
            "plan --tokenizer without the tokens extra",
            "plan",
            "--profile",
            PROFILE,
            "--budget",
            2800,
            "--tokenizer",
            tokenizer,
            expect=2,
        )
        run.expect(
            b"skillslice[tokens]" in got.stderr and got.stdout == b"",
            "install hint on stderr, no output",
        )
        return
    demo = subprocess.run(
        [str(python), str(ROOT / "scripts" / "token_boundary_demo.py")],
        cwd=work,
        env=run.env,
        capture_output=True,
        text=True,
        check=False,
    )
    doc = (ROOT / "docs" / "TOKEN_BUDGETS.md").read_text(encoding="utf-8")
    expected = doc.split("```text\n", 1)[1].split("```", 1)[0]
    run.expect(
        demo.returncode == 0 and demo.stdout == expected,
        "token demo output matches docs/TOKEN_BUDGETS.md",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--wheel", help="Use this prebuilt wheel instead of building one"
    )
    parser.add_argument(
        "--keep", action="store_true", help="Keep the temporary directory"
    )
    parser.add_argument(
        "--with-tokens",
        action="store_true",
        help="Also install the optional tokenizers package (from your package"
        " index) and run the token-budget tests and demo against the wheel",
    )
    args = parser.parse_args()
    started = time.monotonic()
    before = {name: digest(ROOT / name) for name in tracked_files()}
    # On macOS the temporary directory is reached through a symlink.
    temp = Path(tempfile.mkdtemp(prefix="skillslice-review-")).resolve()
    try:
        wheel = build(temp, args.wheel)
        print(f"wheel: {wheel.name}")
        venv = temp / "venv"
        subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
        bin_dir = venv / ("Scripts" if os.name == "nt" else "bin")
        python = bin_dir / ("python.exe" if os.name == "nt" else "python")
        subprocess.run(
            [
                str(python),
                "-m",
                "pip",
                "install",
                "-q",
                "--no-index",
                "--no-deps",
                "--disable-pip-version-check",
                str(wheel),
            ],
            check=True,
        )
        if args.with_tokens:
            subprocess.run(
                [
                    str(python),
                    "-m",
                    "pip",
                    "install",
                    "-q",
                    "--disable-pip-version-check",
                    "tokenizers>=0.21,<1",
                ],
                check=True,
            )
        work = temp / "work"
        for name in before:
            (work / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, work / name)
        run = Runner(work, bin_dir)

        where = subprocess.run(
            [str(python), "-c", "import skillslice; print(skillslice.__file__)"],
            cwd=work,
            env=run.env,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        run.expect(
            Path(where).is_relative_to(venv),
            f"skillslice imported from the wheel: {where}",
        )
        tests = subprocess.run(
            [str(python), "-m", "unittest", "discover", "-s", str(ROOT / "tests")],
            cwd=work,
            env=run.env,
            capture_output=True,
            text=True,
            check=False,
        )
        summary = tests.stderr.strip().splitlines()[-1] if tests.stderr.strip() else ""
        run.expect(
            tests.returncode == 0, f"unit tests against the installed wheel: {summary}"
        )
        check_dependencies(run, wheel)
        tokens_check(run, python, work, with_tokens=args.with_tokens)
        scenario(run, work)
        after = {name: digest(ROOT / name) for name in before}
        run.expect(after == before, "repository files unchanged")
    except CheckFailed as exc:
        print(f"\nREVIEW CHECK FAILED: {exc}")
        return 1
    finally:
        if args.keep:
            print(f"kept: {temp}")
        else:
            shutil.rmtree(temp, ignore_errors=True)
    print(
        f"\nREVIEW CHECK PASSED in {time.monotonic() - started:.1f}s "
        "(sizes in UTF-8 bytes; no network or model calls by skillslice)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
