# SkillSlice

**Keep a backend team's engineering rules in one place. Compile the full
workflow under a budget and fail CI when a checked-in agent skill drifts.**

The default pack is a fictional but concrete FastAPI, PostgreSQL, Alembic and
worker policy. A migration profile does not merely say “test it”: it includes
the team's Alembic head check, lock policy, expand/backfill/contract sequence,
and its database invariants. These are example team rules, not universal
PostgreSQL instructions. Customize the policy in your own pack.

## Try the migration workflow

Python 3.10+. From the repository root:

```sh
python -m venv .venv
. .venv/bin/activate                 # PowerShell: .venv\Scripts\Activate.ps1
python -m pip install .
skillslice plan --profile postgres-migration --budget 2400
skillslice verify-suite skillslice.verify.json
```

Use the [committed native skill](integrations/backend/skillslice-postgres-migration/SKILL.md)
with a client that supports Agent Skills. To compile a fresh one, use
`skillslice export --profile postgres-migration --budget 2400`.
Use `skillslice explain --profile postgres-migration --native --budget 1000`
to inspect a blocked build without returning any prompt text. Verification
returns 1 for a stale/missing artifact and 2 for invalid configuration.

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

## Custom packs and optional MCP

A custom directory contains a JSON array `pack.json` with entries such as
`{"id":"api-errors","tags":["fastapi"],"requires":[]}`, and one UTF-8
`<id>.md` file per card. Optional `profiles.json` maps profile IDs to their
mandatory card IDs, either in the original array form or an object:

```json
{
  "api-contract": {
    "skills": ["api-errors"],
    "description": "Review the team's FastAPI error contract.",
    "signals": [["fastapi", "http"], ["errors", "contract"]],
    "context_guard": []
  }
}
```

Use `skillslice --pack /path/to/pack suggest "FastAPI error contract"`.
Both signal groups must match for a suggestion. A declared context guard adds
a required signal. Suggestions do not load skills. Export and direct profile
loading work even without routing signals. A profile's required dependency
closure must fully fit the budget; the engine never substitutes partial policy.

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
and historical experiments. Opt in with `--bundled extended` before the
subcommand. It is not used by default or needed for the backend workflow.

## Evidence and limits

- [Architecture and verification](docs/ARCHITECTURE.md)
- [Reproducible measurements](docs/MEASUREMENTS.md)
- [Related projects](docs/RELATED_PROJECTS.md)
- [Security model](SECURITY.md) and [contributing](CONTRIBUTING.md)

A [paired local model pilot](eval/README.md) measured policy-phrase recall on
15 synthetic tasks. A preselected profile used 66% fewer input tokens than
the full pack in that setup, but only 3 of 15 tasks matched both rubric checks,
and spot checks found false positives. This is not evidence of better code
review, lower API bills, or a production deployment.
MIT. AI-assisted implementation; tests and benchmark inputs are provided to review.
