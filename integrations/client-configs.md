# Local MCP setup

Install on the machine that runs the client. Replace `/absolute/path/to/python`
with the interpreter where you installed SkillSlice. On Windows, use the path to
`.venv\Scripts\python.exe` (quote paths in the shell; escape backslashes in JSON).

```sh
python -m pip install '.[mcp]'
skillslice audit
skillslice doctor
skillslice setup codex  # Print a mergeable config; does not edit your client
```

### Codex CLI

```sh
codex mcp add skillslice -- /absolute/path/to/python -m skillslice.cli serve
codex mcp list
```

The [Codex MCP guide](https://developers.openai.com/codex/mcp) also describes
manual TOML configuration.

### Claude Code

```sh
claude mcp add --transport stdio skillslice -- /absolute/path/to/python -m skillslice.cli serve
claude mcp list
```

[Claude Code MCP docs](https://code.claude.com/docs/en/mcp)

### Gemini CLI and Cursor

Merge this entry into Gemini CLI's `settings.json` or Cursor's `.cursor/mcp.json`;
keep any existing entries. Check Gemini CLI registration with `gemini mcp list`.

```json
{
  "mcpServers": {
    "skillslice": {
      "command": "/absolute/path/to/python",
      "args": ["-m", "skillslice.cli", "serve"]
    }
  }
}
```

[Gemini CLI MCP docs](https://geminicli.com/docs/tools/mcp-server/) ·
[Cursor MCP docs](https://cursor.com/docs/mcp)

Other clients can use the same command and args if they support local stdio
MCP. Browser/mobile clients and remote runners that cannot launch a local
process need a different transport, not included in this build.

### First call

Ask the agent: “Use SkillSlice to load the profile api-contract with a budget
of 2400 bytes. Show the returned skill headings.” The call is `load_context`
with `{"profile":"api-contract","budget":2400}`. With the default pack it
returns the cards `api-errors`, `tenant-access`, `idempotency` and `smoke-test`.
For auto-discovery use the optional [companion skill](skillslice/SKILL.md) with
the host's skill setup.

Owners may configure a different local pack through the launch args:
`["-m","skillslice.cli","--pack","/path/to/pack","serve"]`.
For token units, install `.[mcp,tokens]` and add
`--tokenizer /path/to/tokenizer.json` after `serve`. The server advertises its
budget unit in the tool description.

Call `load_context` without arguments to list the first 8 IDs and tags, or use find and page to narrow the catalog. The SDK integration test checks the real local stdio handshake, listing and
tool calls. It does not certify every client or its approval settings.

### Optional reuse within one conversation

Call `load_context` with `"have":"new"` to receive a `Digest:` line plus Markdown.
Keep the text in your own context. On a later refresh with the same task
inputs, pass the digest as `have`. An exact match returns a short reuse message;
a changed selection or changed text returns the new digest and Markdown.
After context compaction, a new chat, or if you no longer have the prior text,
omit `have`; do not pass a digest you cannot resolve. The server does not cache
client state. If nothing changed and you already know it, simply omit the call.

### Setup and diagnostics

The setup subcommand prints a config fragment for the selected client. Review
and merge it with your existing settings; it never writes or replaces them.
Use the same machine and virtual environment as the MCP client. The generated
launcher uses Python isolated mode: install into a virtual environment, not only
PYTHONPATH or a user-site install. The doctor subcommand tests initialization,
tool discovery and a real tool call using that launcher. It does not sign in
to, repair, or test any vendor model or client configuration.

### Optional advisory suggestions

When you do not already know the profile, call the same MCP tool:
`load_context({"query":"Review an Alembic migration"})`. It returns a brief
suggestion or an explicit no-match, **never** the skill body. Send
`{"profile":"postgres-migration","budget":2400}` only after checking that the
suggestion fits the task, or call the equivalent CLI command shown in the README.
Do not send identifiable patient records, client facts, secrets, or privileged
case details in queries. Use an explicit profile when the intention is already known.
