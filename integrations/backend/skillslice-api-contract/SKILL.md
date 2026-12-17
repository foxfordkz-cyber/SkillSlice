---
name: skillslice-api-contract
description: "Build a typed FastAPI contract with owned access and stable error responses."
---

# SkillSlice context

## api-errors

Return a stable JSON error envelope with code, generic message, and request_id. Use FastAPI exception handlers so validation failures follow the contract without echoing rejected values. Map conflicts and retryable service failures distinctly. Assert status, envelope, and absence of stack traces with client-level contract tests.

## tenant-access

Derive tenant scope from verified identity and apply it to every lookup and mutation, not the client-provided ID. Include tenant scope in uniqueness rules and cache keys. Add two-tenant fixture checks for reads, writes, lists, and worker jobs; responses must not disclose another tenant's records.

## idempotency

Scope Idempotency-Key by tenant and operation. Store a request fingerprint and result under a database uniqueness constraint; reject reuse with a different request as conflict. Store key retention as a documented team setting. Run parallel sandbox requests and assert a single durable business effect.

## smoke-test

Against an isolated fixture environment, run `python -m pytest -q` and a release smoke path: readiness, create, read, duplicate retry, and expected validation failure. Record actual results and versions. Do not point synthetic tests at production or claim checks that were not run.

