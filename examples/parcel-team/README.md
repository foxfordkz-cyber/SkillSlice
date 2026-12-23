# Example: the rules of a parcel tracking team

An invented team with an invented service: FastAPI, PostgreSQL, SQLAlchemy,
Alembic and Celery. Customers follow parcels, couriers send webhooks. The
rules are written for this example. They are not from a real company and not
advice for every project.

| Path | What it is | Who changes it |
|---|---|---|
| [`rules/*.md`](rules) | 13 cards, one topic each | people |
| [`rules/pack.json`](rules/pack.json) | which card needs which other card | people |
| [`rules/profiles.json`](rules/profiles.json) | six kinds of work, each with its cards | people |
| [`skills/`](skills) | six `SKILL.md` files | only `skillslice export` |
| [`skillslice.verify.json`](skillslice.verify.json) | the skills that CI checks, and the largest size of each | people |
| [`tasks.json`](tasks.json) | ten tasks for the [measurement](MEASUREMENT.md) | people |

`jobs` needs `db-sessions` and `logging`, so the skill for background jobs has
those two cards as well, although its profile names only `jobs` and `testing`.

## Change a rule and see what happens

Install SkillSlice as the [main README](../../README.md#try-it) says and stay
in this directory.

1. The committed skills match the rules. This prints `"ok": true`:

   ```sh
   skillslice verify-suite skillslice.verify.json --pack rules
   ```

2. Add a word to a rule in `rules/logging.md` and run the command again. It
   exits with 1 and names three files, because three kinds of work use the
   logging rules: `background-job`, `courier-integration` and `release`.

3. For each file the message ends with the command that rebuilds it. Delete the
   file, then run that command. For `release` it is:

   ```sh
   skillslice export --pack rules --profile release --budget 5000 --output skills/skillslice-release/SKILL.md
   ```

4. `git diff` now shows the changed rule and the same change in the skill.
   Review and commit both. `git checkout .` undoes the experiment.

The CI of this repository runs the command of step 1, see
[`test.yml`](../../.github/workflows/test.yml).
