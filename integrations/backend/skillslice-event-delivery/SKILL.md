---
name: skillslice-event-delivery
description: "Review an async worker or outbox for duplicate events and safe recovery."
---

# SkillSlice context

## outbox

Write business state and an outbox row in the same PostgreSQL transaction. A relay claims pending rows and publishes outside the database transaction with recoverable leases. Preserve a unique event ID and tolerate redelivery. Test a synthetic interruption after publication and before marking the outbox row sent.

## api-errors

Return a stable JSON error envelope with code, generic message, and request_id. Use FastAPI exception handlers so validation failures follow the contract without echoing rejected values. Map conflicts and retryable service failures distinctly. Assert status, envelope, and absence of stack traces with client-level contract tests.

## idempotency

Scope Idempotency-Key by tenant and operation. Store a request fingerprint and result under a database uniqueness constraint; reject reuse with a different request as conflict. Store key retention as a documented team setting. Run parallel sandbox requests and assert a single durable business effect.

## worker-retries

Retry transient failures at most five total attempts with bounded exponential backoff and jitter; ack only after durable completion. Do not retry invalid messages. Send exhausted jobs to a restricted dead-letter queue with a correlation ID and safe reason code; require operator approval before replay.

## worker-shutdown

On termination stop accepting leases, drain in-flight work within the deployment grace period, and leave unacknowledged jobs eligible for redelivery. Set lease timeouts above expected processing time. Verify a synthetic shutdown during processing yields no duplicate business effect when the job runs again.

## telemetry

Log structured request_id, operation, status, duration_ms, and release_id. Worker logs may add job_id and attempt. Never log headers, raw bodies, credentials, or customer identifiers. Capture p95, error rate, and oldest queued-job age; validate emitted keys and inspect synthetic failure logs before release.

