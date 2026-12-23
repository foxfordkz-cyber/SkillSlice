---
name: skillslice-dependency-update
description: "Use when you add, update or remove a Python package."
---

# SkillSlice context

## dependencies

- Versions are locked in `uv.lock`. Change them with `uv add` or `uv lock --upgrade-package NAME`, never by hand.
- One package for each pull request, with a link to its changelog and a sentence on what affects us.
- A new package needs a reason in the pull request: what we would write ourselves, who maintains it, which license it has.
- Run `uv run pip-audit` before you ask for a review.
- A major version of FastAPI, SQLAlchemy, Pydantic or Celery goes to staging for one day first.

## testing

- `pytest -q` runs against a real PostgreSQL from `compose.test.yml`. Do not replace it with SQLite: locks and constraints behave differently.
- A bug fix starts with a test that fails for the reported reason.
- Test through the HTTP client or the task function. Replace only what is outside our system: couriers, email, the clock.
- Build rows with the factories in `tests/factories.py` and set only the fields that the test is about.
- No `sleep` in tests. Freeze the time or call the task directly.
- CI must pass without reruns. A flaky test is a bug with an owner.

