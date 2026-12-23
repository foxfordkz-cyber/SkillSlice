---
name: skillslice-release
description: "Use when you prepare, run or roll back a production release."
---

# SkillSlice context

## db-migrations

- One Alembic head on `main`. If `alembic heads` prints two, rebase your migration; do not add a merge revision.
- Start each migration with `SET lock_timeout = '2s'`. A failed migration is cheaper than a blocked `parcels` table.
- The old code keeps running during a deploy, so a change takes separate releases: add the column as nullable, write to it, fill old rows, read from it, then drop the old one.
- Create an index with `postgresql_concurrently=True` inside `op.get_context().autocommit_block()`. If it fails, drop the invalid index before the next attempt.
- Add a foreign key or a check as `NOT VALID`, and run `VALIDATE CONSTRAINT` in a later migration.
- Never edit a migration that is already on `main`.

## logging

- Log JSON through `structlog`: `event`, `request_id`, `parcel_id`, `duration_ms`. No sentences built with f-strings.
- Never log names, phone numbers, addresses, tokens or whole request bodies. An internal ID is enough to find the row.
- Pass `request_id` to jobs in the task headers, so one parcel can be followed from the request to the worker.
- `error` means that a person has to act. A retry that will happen by itself is `warning`.
- One log line for each failed attempt, written where the error is handled. Do not log and raise again.

## release

- Release from `main`, one at a time, before 16:00 and not on Friday. Say who is watching.
- Run migrations first, then roll out the API, then the workers. The new schema must work with the old code.
- New behaviour is behind a flag that is off. Turn it on for our test customer, then 10%, then everyone.
- Watch for 15 minutes: the 5xx rate, the p95 of `GET /parcels` and the age of the oldest job. Stop at a 5xx rate above 1%.
- A rollback is the previous image. Never run `alembic downgrade` in production; write a new migration.
- Write the version, the flags and what you saw in the release channel.

