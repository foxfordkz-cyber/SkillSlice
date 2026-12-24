# Standalone Agent Skills starter set

These three folders contain standalone SKILL.md files, with no MCP server or
Python runtime needed for the agent to read them. Install only the one(s) you
need into your client's Agent Skills location and keep each exact directory
name. No file requests blanket tool permissions. See the
[Agent Skills standard](https://agentskills.io/specification) and
[Codex skill setup](https://learn.chatgpt.com/docs/build-skills).

- skillslice-compatible-migration: additive migrations and old-client checks.
- skillslice-medical-data: fictional fixture and access checks, not medical advice.
- skillslice-tenant-log-review: tenant isolation and defensive log redaction.

These are snapshots of profiles: they do not dynamically route tasks, fetch
updates or enforce the budget after you edit/install them. The builder checks
the complete UTF-8 file or optional local tokenizer count prior to exporting
and fails without emitting a partial file on a budget error. The output path
is optional and the builder never overwrites an existing SKILL.md. The folder
must already exist and match the generated skill name.

These three profiles are in the optional catalog, so every command for them
needs `--bundled extended`. Before committing an export, run skillslice
verify-native with the matching profile, budget and SKILL.md path.
Verification is read-only; regenerate to a new file and review the
difference before replacing a stale export.
