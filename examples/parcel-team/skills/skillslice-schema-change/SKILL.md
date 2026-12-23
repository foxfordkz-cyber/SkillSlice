---
name: skillslice-schema-change
description: "Use when you change a table, write an Alembic migration or fill old rows."
---

# SkillSlice context

## db-migrations

- One Alembic head on `main`. If `alembic heads` prints two, rebase your migration; do not add a merge revision.
- Start each migration with `SET lock_timeout = '2s'`. A failed migration is cheaper than a blocked `parcels` table.
- The old code keeps running during a deploy, so a change takes separate releases: add the column as nullable, write to it, fill old rows, read from it, then drop the old one.
- Create an index with `postgresql_concurrently=True` inside `op.get_context().autocommit_block()`. If it fails, drop the invalid index before the next attempt.
- Add a foreign key or a check as `NOT VALID`, and run `VALIDATE CONSTRAINT` in a later migration.
- Never edit a migration that is already on `main`.

## db-backfill

- A backfill is a script in `scripts/backfill/`, not a part of the migration. A migration that updates millions of rows holds locks and cannot be resumed.
- Work in batches of 1,000 rows by primary key, with a commit after each batch and a pause of 100 ms.
- Make it safe to start again: select only rows where the new column is still `NULL`, and print the last ID.
- Run it with `--dry-run` first and write the expected number of rows in the pull request.
- Afterwards count the rows that are still `NULL`. Only a zero allows the next migration to set `NOT NULL`.

## testing

- `pytest -q` runs against a real PostgreSQL from `compose.test.yml`. Do not replace it with SQLite: locks and constraints behave differently.
- A bug fix starts with a test that fails for the reported reason.
- Test through the HTTP client or the task function. Replace only what is outside our system: couriers, email, the clock.
- Build rows with the factories in `tests/factories.py` and set only the fields that the test is about.
- No `sleep` in tests. Freeze the time or call the task directly.
- CI must pass without reruns. A flaky test is a bug with an owner.

