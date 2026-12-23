---
name: skillslice-api-endpoint
description: "Use when you add or change an HTTP endpoint: errors, pages, access, transactions, tests."
---

# SkillSlice context

## api-errors

- Every error response is `{"code": "...", "message": "...", "request_id": "..."}`. Clients branch on `code`, so a published code never changes its meaning.
- Codes live in `app/errors.py`. Raise `AppError(code, status)`; do not build a `JSONResponse` in a route.
- Our handler for `RequestValidationError` replaces the FastAPI default. It names the wrong field and never repeats the value, because the value can be a phone number.
- 404 for a missing row, 409 for a state conflict, 422 for invalid input, 503 with `Retry-After` when a dependency is down.
- Never put `str(exc)` in a response. Log it with the `request_id` instead.

## api-pagination

- Lists use a cursor, not `OFFSET`. Parcels are inserted all the time, and an offset skips or repeats rows.
- Order by `(created_at, id)`; the cursor is the base64 of the last pair. Clients treat it as opaque.
- `limit` is 50 by default and 200 at most. Read `limit + 1` rows to know whether a next page exists.
- Response: `{"items": [...], "next_cursor": "..."}`, with `null` on the last page. Do not return a total count.
- A cursor that cannot be decoded is error code `invalid_cursor`, status 422.
- Every new filter needs an index that also covers the sort columns. Attach the `EXPLAIN` output to the pull request.

## api-access

- The customer ID comes from the verified token (`current_customer`), never from the path, the query or the body.
- Put the owner into the query itself: `where(Parcel.id == parcel_id, Parcel.customer_id == customer.id)`. Do not load first and compare later.
- Another customer's parcel is 404, not 403. A 403 confirms that the parcel exists.
- Support staff use the separate `/internal` router. Do not add an `is_admin` branch to a public route.
- Each new route gets a test with two customers, where the second one asks for the first one's parcel.

## db-sessions

- One `AsyncSession` per request, from the `get_session` dependency. Do not share a session between tasks started with `asyncio.gather`.
- The service function commits, the route does not. One business action is one transaction.
- No HTTP call and no queue call inside a transaction: a slow courier would hold our row locks.
- A status change locks the row first: `select(Parcel).where(...).with_for_update()`. Check the current status after the lock, not before it.
- Uniqueness belongs in a database constraint. Catch `IntegrityError` and turn it into a 409.

## testing

- `pytest -q` runs against a real PostgreSQL from `compose.test.yml`. Do not replace it with SQLite: locks and constraints behave differently.
- A bug fix starts with a test that fails for the reported reason.
- Test through the HTTP client or the task function. Replace only what is outside our system: couriers, email, the clock.
- Build rows with the factories in `tests/factories.py` and set only the fields that the test is about.
- No `sleep` in tests. Freeze the time or call the task directly.
- CI must pass without reruns. A flaky test is a bug with an owner.

