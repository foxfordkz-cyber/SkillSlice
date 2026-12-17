# Short project instruction files

Choose one copy appropriate for your client: AGENTS.md (Codex and compatible
hosts), CLAUDE.md (Claude Code), or GEMINI.md (Gemini CLI). Do not load duplicate
copies in one client. If your repo already has a project instruction file,
merge only the relevant paragraph. Do not replace that file with this example.

Install the companion SkillSlice skill separately if you want the detailed
on-demand workflow. The project guide is a short dispatch rule, not the skill
catalog. No file configures MCP credentials or authorizes actions.

```sh
skillslice guide codex
skillslice guide claude
skillslice guide gemini
skillslice guide codex --output ./AGENTS.md
```

The last command creates a new file only and refuses to overwrite any
existing file. For more on file discovery and supported versions, see
[Codex AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md),
[Claude Code project memory](https://code.claude.com/docs/en/memory) and
[Gemini CLI project context](https://geminicli.com/docs/cli/gemini-md/).
