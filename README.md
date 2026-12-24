# SkillSlice

A backend team writes its engineering rules once, as short Markdown cards.
SkillSlice builds one agent skill (`SKILL.md`) for each kind of work: a new
endpoint, a migration, a background job. CI fails when a committed skill no
longer matches the rules.

## Why

- **One file with all rules** (`AGENTS.md`, `CLAUDE.md`) is loaded for every
  task, also for a typo in the README.
- **Skills written by hand** repeat rules. The logging rules belong to jobs, to
  webhooks and to releases. Someone changes one copy and forgets the others.
- **SkillSlice** keeps each rule in one card. A card names the cards it needs,
  and a skill always contains all of them. If they do not fit the size you
  allow, the build stops and says so. It never leaves out a rule silently.

How much text this saves was counted for an example team with 13 cards, six
skills and ten typical tasks:

> All rules in one file: 8,240 bytes for every task. With skills: 672 to
> 5,905, median 3,028 (63% less).

This is a count of text, not a proof of better answers. It assumes that the
agent picks the right skill, and a session that loads all six skills reads
twice as much as the one file. The [table, method and
limits](examples/parcel-team/MEASUREMENT.md) are next to the example;
`python scripts/measure_tasks.py` repeats the count.

The saving comes from the split into skills, not from this tool. On [15 public
skills](docs/PUBLIC_SKILLS.md) one skill is 92% less text than one file with
all of them, and the published files, written by hand, save the same 92%. What
SkillSlice adds is that a skill contains every card it requires, and that CI
sees when it is out of date.

You do not need SkillSlice if your rules fit on one page, or if most of your
sessions touch every kind of work. Similar tools exist, see
[related projects](docs/RELATED_PROJECTS.md).

## Try it

Python 3.10 or newer. The tool has no dependencies.

```sh
git clone https://github.com/foxfordkz-cyber/SkillSlice
cd SkillSlice
python -m venv .venv
. .venv/bin/activate                 # Windows: see below
python -m pip install .
cd examples/parcel-team
skillslice verify-suite skillslice.verify.json --pack rules
```

On Windows activate with `.venv\Scripts\Activate.ps1` in PowerShell or
`.venv\Scripts\activate.bat` in cmd. If PowerShell answers that running scripts
is disabled, use cmd.

The last command prints `"ok": true`: the six committed skills are what the rules produce.
Now add a word to `rules/logging.md` and run the last command again. It exits
with 1 and names the three skills that contain this rule, each with the command
that rebuilds it. The [example's README](examples/parcel-team/README.md)
continues from here.

## Write your own rules

Make a directory `rules` in your project with these three files.

`rules/pack.json` lists the cards. `tags` are words for searching, written like
the IDs: lowercase letters, digits and hyphens. `requires` names the cards that
must come along:

```json
[
  {"id": "api-errors", "tags": ["fastapi"], "requires": []},
  {"id": "tenant-access", "tags": ["fastapi", "security"], "requires": ["api-errors"]}
]
```

`rules/profiles.json` lists the kinds of work. Each one becomes a skill. The
agent reads the description to decide whether it needs the skill, so say when
to use it, in at most 1,024 characters:

```json
{
  "api-contract": {
    "skills": ["tenant-access"],
    "description": "Use when you add or change an HTTP endpoint."
  }
}
```

The text of each card is in a file with its ID, here `rules/api-errors.md` and
`rules/tenant-access.md`. Then check the rules and build the skill:

```sh
skillslice audit --pack rules          # every card is readable, every profile fits
mkdir -p .claude/skills/skillslice-api-contract
skillslice export --pack rules --profile api-contract --budget 5000 --output .claude/skills/skillslice-api-contract/SKILL.md
```

- Claude Code reads project skills from
  [`.claude/skills/`](https://code.claude.com/docs/en/skills), Codex from
  [`.agents/skills/`](https://developers.openai.com/codex/skills). The directory
  of the skill must be named `skillslice-` plus the profile.
- `--budget` is the largest size you accept, in UTF-8 bytes. To see the size
  that a skill needs, run
  `skillslice explain --native --pack rules --profile api-contract --budget 5000`.
  `plan` shows a smaller number, because it counts the cards without the header
  of the file.
- `export` does not overwrite a file. Delete the old one first.
- One card and one built skill can each have at most 32 KiB, one profile can
  name 12 cards, one pack can have 32 profiles.
- If your team works on Windows, put `*.md text eol=lf` into `.gitattributes`
  before the first export. Files are compared byte by byte, so other line ends
  count as a difference.
- For CI, list your skills in a file like
  [`skillslice.verify.json`](examples/parcel-team/skillslice.verify.json) and run
  `skillslice verify-suite`. It returns 0 if all are current, 1 if a skill is
  stale or missing, and 2 if the input is wrong.

A mistake in these files gives a message with the file, the line and the fix:

```text
skillslice: rules/pack.json:3: card "tenant-access" requires "api-error", which is not in this file. Fix: did you mean "api-errors"? Otherwise add a card with that ID
```

### If you already have skills

Copy the text of each `SKILL.md` into a card. Leave out its header, both `---`
lines and all between them: the description belongs in `profiles.json`, and
SkillSlice writes a new header. Only the text of a card is copied. Scripts and other files next to
the old `SKILL.md` do not come along, and `audit` names each link that will not
work. Two skills that need the same text can then require one card.

## The bundled rules

Without `--pack` the tool uses 15 bundled cards: the policy of an invented team
with FastAPI, PostgreSQL, Alembic and workers. They are an example, not
universal PostgreSQL instructions. The migration profile, for example, contains
the check for one Alembic head, the lock policy, the steps of a compatible
change and the database invariants. See the
[committed skill](integrations/backend/skillslice-postgres-migration/SKILL.md)
or build it with
`skillslice export --profile postgres-migration --budget 2400`.

## Review the budget promise in one command

```sh
python scripts/reviewer_check.py
```

It builds a wheel, installs it with `--no-index` into a fresh virtual
environment outside the checkout, runs the unit tests against that wheel and
then, on temporary copies, checks `postgres-migration`: `verify-suite`
passes, `explain`/`export` block at exactly B-1 UTF-8 bytes without writing
a file, an intentional edit of the copy is reported as drift (exit 1), and a
broken inventory exits 2. It takes a few seconds, uses no model and makes no
network call from SkillSlice; pass `--wheel` with a prebuilt wheel if pip
would otherwise fetch setuptools for the build.
`--with-tokens` also installs the optional `tokenizers` package from your
index and checks [token budgets](docs/TOKEN_BUDGETS.md) against the wheel.
[`tests/test_budget_contract.py`](tests/test_budget_contract.py) checks
`plan`, `render`, `export`, `explain`, `verify-native` and `verify-suite` on
40 seeded random dependency graphs plus diamond, chain, cycle and
missing-card cases with Cyrillic, Kazakh and emoji text, against an oracle
that does not call the planner.

This checks **size, completeness and drift only**. It does not measure
whether a model answers better with the skill; that is the separate,
unchanged [pilot](eval/README.md) below.

## Suggestions, token budgets and MCP

A profile can also have two groups of words, `signals`. `skillslice suggest`
names a profile if the question contains a word from both groups:

```json
{
  "api-contract": {
    "skills": ["tenant-access"],
    "description": "Use when you add or change an HTTP endpoint.",
    "signals": [["fastapi", "http"], ["errors", "contract"]],
    "context_guard": []
  }
}
```

```sh
skillslice suggest "FastAPI error contract" --pack rules
```

A `context_guard` adds words of which one must be present. Suggestions do not
load skills. Export and direct profile loading work without signals.

Budgets default to UTF-8 **bytes**, an additive and portable size bound, not
tokens. For model-token budgets install the optional `tokens` extra and pass a
compatible local `tokenizer.json` with `--tokenizer`. The tokenizer path counts
the entire candidate exactly; token counts at boundaries cannot generally be
added. Neither mode estimates provider billing or includes the entire chat.
`plan`, `render`, `compare`, `export`, `verify-native`, `explain` and the
MCP commands accept `--tokenizer`; `verify-suite` budgets are bytes only. See
[token budgets](docs/TOKEN_BUDGETS.md) for a one-command offline demo.

The core has no runtime dependencies and does not fetch anything. For discovery
and dynamic delivery install `python -m pip install '.[mcp]'`, then run
`skillslice doctor` and see the [client setup](integrations/client-configs.md).
Do not send secrets, private client data or personal records through an agent.

The broader 100-card instructional catalog is **optional**, kept for examples
and historical experiments. Opt in with `--bundled extended`. It is not used
by default or needed for the backend workflow.

## Evidence and limits

- [Architecture and verification](docs/ARCHITECTURE.md)
- [Reproducible measurements](docs/MEASUREMENTS.md) and [a count on 15 public
  skills](docs/PUBLIC_SKILLS.md)
- [Changes](CHANGELOG.md)
- [Related projects](docs/RELATED_PROJECTS.md)
- [Security model](SECURITY.md) and [contributing](CONTRIBUTING.md)

A [paired local model pilot](eval/README.md) measured policy-phrase recall on
15 synthetic tasks. A preselected profile used 66% fewer input tokens than
the full pack in that setup, but only 3 of 15 tasks matched both rubric checks,
and spot checks found false positives. This is not evidence of better code
review, lower API bills, or a production deployment.

MIT. AI-assisted implementation; tests and benchmark inputs are provided to review.
