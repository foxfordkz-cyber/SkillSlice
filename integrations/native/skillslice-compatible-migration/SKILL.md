---
name: skillslice-compatible-migration
description: "Guide an additive database migration and verify older clients still work."
---

# SkillSlice context

## product

Name the user, the job they need done, and one outcome you can observe. Split must-have from later ideas. Write one acceptance check for the happy path and one for failure. List assumptions separately from validated facts. Choose the smallest useful release and say what would make you change direction.

## architecture

Draw components, their owners, and a request and failure flow. State the system of record and the invariant that cannot be lost. Pick the simplest architecture that meets expected load. Record one rejected alternative and its tradeoff. Keep network boundaries and state transformations explicit.

## postgres

Put critical invariants in constraints and transaction boundaries. Check the actual query shape before adding indexes. Use additive, reversible migrations where possible and describe backfill and rollback. Test concurrent writes rather than assuming application-level prechecks prevent races. Separate test and production credentials.

## arch-migration-expand

Split a breaking schema change into expand, migrate, validate, and contract phases. Document which old and new app versions can operate at each phase. Surface locking and backfill risks. Add checks for rollback readiness and for removal of compatibility code.

## tests

Test behavior at the user-facing entry point and protect one real failure mode. Include negative inputs, persistence round trips and at least one integration case. Avoid mocking the invariant you are testing. Identify fixtures and test commands. Report which checks actually ran and which remain unverified.

## build-contract-testing

Capture only the cross-service promises a consumer depends on. Put one contract example in each direction and exercise the error shape. Run provider verification against published consumer expectations before release. Define how incompatible transitions are announced and retired.

