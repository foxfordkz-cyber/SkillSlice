---
name: skillslice-background-job
description: "Use when you add or fix a Celery task or a scheduled job."
---

# SkillSlice context

## db-sessions

- One `AsyncSession` per request, from the `get_session` dependency. Do not share a session between tasks started with `asyncio.gather`.
- The service function commits, the route does not. One business action is one transaction.
- No HTTP call and no queue call inside a transaction: a slow courier would hold our row locks.
- A status change locks the row first: `select(Parcel).where(...).with_for_update()`. Check the current status after the lock, not before it.
- Uniqueness belongs in a database constraint. Catch `IntegrityError` and turn it into a 409.

## logging

- Log JSON through `structlog`: `event`, `request_id`, `parcel_id`, `duration_ms`. No sentences built with f-strings.
- Never log names, phone numbers, addresses, tokens or whole request bodies. An internal ID is enough to find the row.
- Pass `request_id` to jobs in the task headers, so one parcel can be followed from the request to the worker.
- `error` means that a person has to act. A retry that will happen by itself is `warning`.
- One log line for each failed attempt, written where the error is handled. Do not log and raise again.

## jobs

- A task takes IDs, not objects, and reads the row again when it starts. The row may have changed in the queue.
- Queue a task only after the commit. Otherwise the worker can start before the row is visible.
- Declare tasks with `acks_late=True` and `reject_on_worker_lost=True`. A task can therefore run twice, so every task must be idempotent.
- For an email or a payment, first insert a row with a unique key such as `(parcel_id, kind)`. If the insert conflicts, stop. A claim that is still without `sent_at` after 10 minutes goes to a person, because nobody knows whether it was sent.
- Retry only network errors and 5xx answers: at most 5 times, exponential backoff with jitter. An invalid payload fails at once.
- `soft_time_limit=50`, `time_limit=60`. Split longer work into several tasks.

## testing

- `pytest -q` runs against a real PostgreSQL from `compose.test.yml`. Do not replace it with SQLite: locks and constraints behave differently.
- A bug fix starts with a test that fails for the reported reason.
- Test through the HTTP client or the task function. Replace only what is outside our system: couriers, email, the clock.
- Build rows with the factories in `tests/factories.py` and set only the fields that the test is about.
- No `sleep` in tests. Freeze the time or call the task directly.
- CI must pass without reruns. A flaky test is a bug with an owner.

