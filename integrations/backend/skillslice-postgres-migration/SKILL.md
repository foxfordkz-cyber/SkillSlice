---
name: skillslice-postgres-migration
description: "Review a PostgreSQL/Alembic migration using the team's release rules."
---

# SkillSlice context

## alembic-head

Require exactly one Alembic head in the deployable branch. Compare `python -m alembic heads` with the expected revision and explicitly review merge revisions. In a disposable database only, run `python -m alembic upgrade head` from both empty state and the previous release revision; verify API behavior afterward.

## expand-contract

Expand with additive schema, then deploy compatible readers and writers. Backfill in resumable batches of at most 500 rows with progress checkpoints and conflict-safe writes. Reconcile missing and mismatched rows. Contract only in a separate release after old clients are gone and a rollback window closes.

## ddl-locks

Set a 2-second lock timeout and 30-second statement timeout for routine DDL in this fictional deployment. Use reviewed separate limits for approved long work. PostgreSQL concurrent index creation needs Alembic autocommit outside a transaction block; document its transaction effects and check index validity before declaring success.

## postgres-invariants

Put uniqueness and referential integrity in PostgreSQL constraints. Use transactions for state transitions and map integrity errors to a stable API response. Keep external calls outside transactions. Run synchronized integration tests with a throwaway database to validate the chosen invariant under competing writes.

