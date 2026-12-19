# Contributing

1. Open a small change describing the user problem and the observable result.
2. For a skill, add a catalog entry and its UTF-8 Markdown file, use specific
   tags, and keep required dependencies explicit. Do not include credentials,
   external instructions to execute, or contributor/customer data.
3. Run `python -m unittest discover -s tests -v`, `skillslice audit` and
   `python scripts/reviewer_check.py`.
4. Update the README if the CLI or threat model changes. Do not report a
   context-size reduction as an API bill or a model-quality improvement.
