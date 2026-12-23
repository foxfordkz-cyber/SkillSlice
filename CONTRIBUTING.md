# Contributing

1. Open a small change describing the user problem and the observable result.
2. For a skill, add a catalog entry and its UTF-8 Markdown file, use specific
   tags, and keep required dependencies explicit. Do not include credentials,
   external instructions to execute, or contributor/customer data.
3. Run `python -m unittest discover -s tests -v`, `skillslice audit` and
   `python scripts/reviewer_check.py`. After a change in `examples/parcel-team`
   rebuild its skills and run `python scripts/measure_tasks.py --update`.
4. Update the README if the CLI or threat model changes. Do not report a
   context-size reduction as an API bill or a model-quality improvement.

## Refresh an exported skill

If `skillslice verify-suite skillslice.verify.json` reports a stale export,
edit the source card or profile first, not the generated `SKILL.md`. Look up
its profile, budget, and destination in `skillslice.verify.json`. For example,
preview the migration skill with the same budget CI uses:

```sh
skillslice export --profile postgres-migration --budget 2800
```

To refresh the file, rerun with `--output` pointing to a new path ending in
`SKILL.md`. Review the generated text against the committed export, then
replace `integrations/backend/skillslice-postgres-migration/SKILL.md`
with the reviewed file. Run `skillslice verify-suite skillslice.verify.json`
again and commit both the source change and the refreshed export.
