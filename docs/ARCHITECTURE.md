# Architecture and tradeoffs

**Goal:** keep one approved database-migration checklist consistent across
AI coding clients. The repository stores it once; CI fails if the exported
skill no longer matches its source. Other workflows use the same mechanism.

    local pack + approved profile
      -> validate names and dependency graph
      -> build complete dependency closure under a hard budget
      -> native SKILL.md for known work, or one read-only local MCP tool
      -> verify-suite: read-only release gate against a checked-in inventory

| Area | Decision | Tradeoff |
|---|---|---|
| Source of truth | Local Markdown cards plus typed IDs, dependency edges and profile manifests | Needs manual ownership and review; no auto-fetch of external guidance |
| Delivery | Compile native files for known workflows; optional MCP for routing or discovery | Native snapshots need verification after updates; MCP adds schema and call overhead |
| Selection | Named profiles are all-or-nothing; lexical suggestions remain advisory | Empty/ambiguous requests may require a follow-up |
| Budget | Validate complete rendered payload under UTF-8 or compatible local tokenizer budget | No claim about provider prompt framing, language model quality, or invoices |
| Verification | Rebuild and compare exact bytes, including header and required cards; return 1 for drift, 2 for invalid configuration or input | Human review is still required when approving source changes; matching is not a signature |
| Trust | No listening network service, private data, arbitrary model-selected paths, or permission grants | Clients may forward selected text to a model provider; only share approved packs |

Keep generated native files LF through the repository's Git attributes.
The verifier cannot detect missing intent in the approved source itself:
editing both source and export makes them match, so review the source diff.

## Portfolio acceptance evidence

- All three bundled native files verify against the checked-in profile source.
- Removing the old-client contract-testing card from the exported migration
  file returns exit 1 and leaves that file untouched.
- The integration test runs a real local MCP handshake and call, not a mocked server.
- Prior version checks confirmed Codex discovery of native files. No live
  Claude/Gemini acceptance or user adoption measured.
- Target: a developer following the README can activate the migration skill
  within 5 minutes without the maintainer. **Not yet independently timed.**

Portfolio description: *A Python context compiler and read-only MCP server
that transmits dependency-complete engineering checklists under a strict
budget and prevents stale exports in CI.* AI-assisted implementation; review
and test evidence is linked with the code. Do not describe it as a hosted service,
certified healthcare tool, or proven provider-billing reduction.

## Release inventory

The GitHub Actions job invokes one command, verify-suite with
skillslice.verify.json, instead of maintaining one command per profile.
The inventory bounds export count, accepts only explicit project-relative
paths, rejects traversal, symlinks and Windows junctions, and records one size
budget per export. Verification detects absent files and compares bytes beside the
profile's declared dependencies. A stale file can report missing section IDs
without printing content. A matching heading is not proof the card is present
or correct; if the bytes differ, the export fails either way. Configuration
and output are local only; the inventory does not confer read/write privileges.

Exit codes follow one rule: 1 means the artifact drifted, 2 means the
request or its inputs are invalid. An export that is missing, differs by one
byte, is not valid UTF-8 or exceeds 32 KiB is drift (1), in `verify-native`
and in `verify-suite`, which still reports every other export. An unknown
profile, a dependency cycle or unknown card, a missing card file, an
inventory budget below the exact native size, a traversal path, or an
export path that is a symlink, hard link or directory is a configuration or
safety refusal (2) with no partial report. `export --output` writes to a
hidden temporary file and publishes it with a hard link, so a failed or
interrupted write leaves no truncated SKILL.md. On Linux the temporary file has
no name, on Windows the system deletes it with the process, so a killed export
leaves nothing. macOS has neither: there a killed export can leave a hidden
`.SKILL.md.*.tmp`. On filesystems without hard links the file is created
directly and removed on error; a kill at that moment can leave a partial file.

`python scripts/reviewer_check.py` exercises this contract from a clean
wheel outside the checkout; `tests/test_budget_contract.py` compares every
command at budgets B-1, B and B+1 with an independent oracle on seeded graphs.

For small budgets, explain-profile preflights the exact render and outputs the
direct roots and incoming dependency edges, required size, and deficit. It
does not output card text, remove dependencies, or issue an external call.
The main portfolio evidence remains CI integrity of one concrete workflow,
not the number of cards or any paid usage claim.
