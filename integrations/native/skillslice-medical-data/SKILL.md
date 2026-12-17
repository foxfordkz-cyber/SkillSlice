---
name: skillslice-medical-data
description: "Plan synthetic medical-data fixtures and access review, not diagnosis or treatment."
---

# SkillSlice context

## threat-model

Identify assets, trust boundaries, privileges, and external input. List how a failure would affect confidentiality, integrity or availability. Prefer least privilege, deny-by-default auth, bounded inputs and careful secret handling. Test rejected access and correct isolation using authorized defensive checks. Document residual risks; never treat a checklist as certification.

## privacy

Inventory data and justify collection, retention and visibility field by field. Minimize personal details and strip them from logs and sample data. Define deletion and access boundaries. Treat user content as untrusted text. Do not send sensitive data to a provider without verifying authorization and scope.

## health-synthetic

Make fixtures from invented patients, dates and identifiers. Include missing fields, duplicate records and uncommon formats without copying real cases. Label them synthetic at every export. Verify demos and logs never pull from a live clinical database.

## health-access-review

Map who can view or change each data class for an approved purpose. Test both allowed and forbidden access with synthetic records. Keep access audits separate from clinical contents. Require someone authorized to review exceptions and remove stale grants.

