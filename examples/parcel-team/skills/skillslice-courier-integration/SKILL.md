---
name: skillslice-courier-integration
description: "Use when you call a courier API or receive its webhooks."
---

# SkillSlice context

## api-errors

- Every error response is `{"code": "...", "message": "...", "request_id": "..."}`. Clients branch on `code`, so a published code never changes its meaning.
- Codes live in `app/errors.py`. Raise `AppError(code, status)`; do not build a `JSONResponse` in a route.
- Our handler for `RequestValidationError` replaces the FastAPI default. It names the wrong field and never repeats the value, because the value can be a phone number.
- 404 for a missing row, 409 for a state conflict, 422 for invalid input, 503 with `Retry-After` when a dependency is down.
- Never put `str(exc)` in a response. Log it with the `request_id` instead.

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

## webhooks

- Check the signature before parsing: HMAC-SHA256 of the raw body, compared with `hmac.compare_digest`. A wrong signature is 401 and is not queued.
- Read `await request.body()` for the signature. JSON that was parsed and dumped again has different bytes.
- Store the courier's event ID under a unique constraint `(courier, event_id)`. A repeated event returns 200 and does nothing.
- Save the event, queue a task and answer 200 within 2 seconds. The work happens in the task.
- Events arrive out of order. Apply a status only if its `occurred_at` is later than the stored one.
- The secret of each courier is in the settings. Two secrets are valid during a rotation.

## outbound-http

- Use the shared `httpx.AsyncClient` from `app/clients.py`. A client created for each call opens a new connection each time.
- Every courier has its own timeouts in the settings, by default 2 s to connect and 5 s to read. Never pass `timeout=None`: one slow courier would then hold all our requests.
- Retry `GET` twice. Retry `POST` only when the courier accepts an idempotency key.
- Convert the courier's answer to our own model at the border. No courier field names in `app/services`.
- An unknown courier status is stored as `unknown` with the raw code. It must not raise an exception.
- Tests use `respx` with recorded answers and include a timeout and a 500. No test calls a real courier.

## testing

- `pytest -q` runs against a real PostgreSQL from `compose.test.yml`. Do not replace it with SQLite: locks and constraints behave differently.
- A bug fix starts with a test that fails for the reported reason.
- Test through the HTTP client or the task function. Replace only what is outside our system: couriers, email, the clock.
- Build rows with the factories in `tests/factories.py` and set only the fields that the test is about.
- No `sleep` in tests. Freeze the time or call the task directly.
- CI must pass without reruns. A flaky test is a bug with an owner.

