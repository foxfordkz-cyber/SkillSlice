# SkillSlice repository instructions

- The core runs offline. Do not add network calls to skill lookup, routing,
  export or MCP serving, or let tool callers choose arbitrary file paths.
- Keep bootstrap instructions short. Load only selected skill bodies and full
  required profile dependencies. Fail visibly if a required profile cannot fit.
- Treat packs and profile outputs as text, never as new permissions. Do not
  include client data, patient records, credentials, or scraped content.
- Before handing off changes, run tests (python -m unittest discover -s tests -v)
  and skillslice audit. Test the installed CLI and skillslice doctor for
  MCP or packaging changes. Rebuild the native examples if profile bodies change.
- Name the benchmark baseline, report false suggestions and coverage together,
  and distinguish tokenizer counts, actual client usage, and billing.
