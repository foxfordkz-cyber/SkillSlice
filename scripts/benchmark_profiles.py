"""Fixed QA fixtures for named workflow profiles vs free tag selection."""

import json
from statistics import median

from skillslice.cli import DEFAULT
from skillslice.core import Pack, PackError, byte_count, plan

# Synthetic tasks and deliberately declared workflow IDs, not a blind routing set.
CASES = (
    (
        "reliable-events",
        ["transactions", "delivery", "deduplication"],
        2050,
        ["arch-outbox", "arch-idempotency"],
    ),
    (
        "compatible-migration",
        ["migrations", "compatibility", "contract-testing"],
        2050,
        ["arch-migration-expand", "build-contract-testing"],
    ),
    (
        "tenant-log-review",
        ["multitenant", "authz", "redaction"],
        1690,
        ["secure-tenant-isolation", "secure-log-redaction"],
    ),
    (
        "safe-upload",
        ["uploads", "storage", "rotation"],
        1460,
        ["secure-uploads", "secure-credential-rotation"],
    ),
    (
        "oss-redistribution",
        ["oss", "licensing", "legal-research"],
        1370,
        ["legal-oss-license", "legal-evidence"],
    ),
    (
        "vendor-data-review",
        ["agreements", "vendors", "retention", "deletion"],
        1510,
        ["legal-data-processing", "legal-retention"],
    ),
    (
        "medical-data",
        ["fixtures", "testing", "medical", "access", "audit"],
        1430,
        ["health-synthetic", "health-access-review"],
    ),
    ("kazakh-writing", ["writing", "style", "kk"], 1150, ["write-natural-kk"]),
    (
        "incident-legal-review",
        ["incident", "notice", "legal"],
        700,
        ["legal-incident-notice"],
    ),
)


def benchmark():
    pack = Pack.load(DEFAULT)
    rows = []
    for name, tags, budget, primary in CASES:
        required = set(pack.closure(primary))
        diagnostic = plan(pack, 32768, explicit=primary)
        expected_abstain = diagnostic.spent > budget
        modes = {
            "tags": {"tags": tags},
            "profile": {"explicit": pack.resolve_profile(name)},
            "manual_oracle": {"explicit": primary},
        }
        case = {
            "profile": name,
            "tags": tags,
            "budget": budget,
            "required": sorted(required),
            "minimal_manual_bytes": diagnostic.spent,
            "expected_abstain": expected_abstain,
            "modes": {},
        }
        for mode, kwargs in modes.items():
            try:
                got = plan(pack, budget, **kwargs)
                assert got.spent == byte_count(got.text) <= budget
                case["modes"][mode] = {
                    "bytes": got.spent,
                    "selected": got.selected,
                    "covered": required <= set(got.selected),
                    "unneeded": sorted(set(got.selected) - required),
                    "abstain": not got.selected,
                }
            except PackError:
                case["modes"][mode] = {
                    "bytes": 0,
                    "selected": [],
                    "covered": False,
                    "unneeded": [],
                    "abstain": True,
                }
        rows.append(case)
    summary = {}
    for mode in modes:
        normal = [c["modes"][mode] for c in rows if not c["expected_abstain"]]
        negative = [c["modes"][mode] for c in rows if c["expected_abstain"]]
        summary[mode] = {
            "complete_workflows": sum(r["covered"] for r in normal),
            "workflow_count": len(normal),
            "correct_budget_abstain": sum(r["abstain"] for r in negative),
            "median_bytes_when_complete": median(
                [r["bytes"] for r in normal if r["covered"]] or [0]
            ),
        }
    return {"unit": "utf8_bytes", "summary": summary, "cases": rows}


if __name__ == "__main__":
    print(json.dumps(benchmark(), indent=2))
