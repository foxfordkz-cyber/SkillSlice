---
name: skillslice-tenant-log-review
description: "Review tenant isolation and redact sensitive data from application logs."
---

# SkillSlice context

## product

Name the user, the job they need done, and one outcome you can observe. Split must-have from later ideas. Write one acceptance check for the happy path and one for failure. List assumptions separately from validated facts. Choose the smallest useful release and say what would make you change direction.

## architecture

Draw components, their owners, and a request and failure flow. State the system of record and the invariant that cannot be lost. Pick the simplest architecture that meets expected load. Record one rejected alternative and its tradeoff. Keep network boundaries and state transformations explicit.

## secure-tenant-isolation

Map tenant boundaries across queries, cache keys, queues, and exports. Make the tenant identifier mandatory at the data boundary and verify it against authenticated identity. Add synthetic cross-tenant denial tests for reads, writes, and background jobs.

## observability

Instrument latency, errors, saturation and meaningful business outcomes. Separate readiness from liveness. Redact secrets and identifiers in logs. Set a service-level target and alert on user impact. Measure p50 and p95 on an identified workload, documenting warm-up, sample count and limitations.

## secure-log-redaction

Classify event fields by sensitivity, then define an allowlist for identifiers and diagnostic details. Verify that representative requests and failures produce useful events without credentials, request bodies, or private records. Document retention, access, and deletion rules.

