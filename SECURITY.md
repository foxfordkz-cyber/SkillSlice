# Security model

SkillSlice is a local formatter, not an agent or sandbox. The default command
does not call a model, run shell commands, read the environment, browse the
workspace, or install packs. A manual `--pack` input opens only the manifest
and files named by validated IDs. Inspect a custom pack and its tokenizer
before use; do not use a pack in a directory another user can modify while it
is being read. POSIX no-follow, file-type, hard-link and size checks are
defense in depth, not a boundary against a hostile local filesystem. The
bundled cards may have several hard links, because `uv` installs files that way.

Possible credentials matching a small set of high-signal patterns block
rendering. This is not comprehensive secret detection. Plaintext skill
content may contain harmful instructions: review it before supplying it to
any model. The pack hash tracks exact output bytes; it is not a signature
and does not establish author identity. No tool permission changes, API keys
or hosted service are required. Protect generated output like input context.

Before sharing a suspected issue, remove credentials, personal data and
customer data. If the project's maintainer has enabled GitHub private
vulnerability reporting, use it; otherwise ask for a private way to report.

## MCP transport

`serve` uses local stdio only. There is no listening socket, tool to run
programs, or path argument exposed to the model. The host can forward returned
skill text to its model provider. Do not expose packs with private material to
clients you do not trust. The budget covers the Markdown payload only; schemas,
protocol wrappers and client instructions may consume additional context.

The optional `have` field only detects identical rendered content. A digest
is neither an access token nor proof of trust. The server parses and checks
the input pack again before confirming a match; a digest does not bypass pack
checks. It stores no conversation or cache shared across users.

For healthcare or legal applications, keep identifiable records and case facts
out of public packs and demonstration prompts. Verify current authoritative
sources for the relevant jurisdiction, ask qualified reviewers for decisions,
and confirm the MCP host's disclosure and retention policies. This tool is
not a clinical decision system, legal database or regulatory certification.
