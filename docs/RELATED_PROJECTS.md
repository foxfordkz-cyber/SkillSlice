# Where SkillSlice fits

This is a dependency-aware local selector, not a model compressor or a
general documentation index. The following comparison is based on primary
documentation and selected entry points, not side-by-side performance tests.

| Project | Mechanism verified | What it means for SkillSlice |
|---|---|---|
| [Agent Skills specification](https://agentskills.io/specification#progressive-disclosure) | Hosts discover small metadata, load a selected skill's instructions, and consult supporting files on demand. | Staged loading is not new. Compare against manually loading the few needed cards, not only against pasting all 100. |
| [Context7](https://github.com/upstash/context7/blob/master/packages/mcp/src/index.ts), [API](https://github.com/upstash/context7/blob/master/docs/api-guide.mdx) | Resolves a library identity and returns scoped documentation snippets; hosted endpoints still back the local wrapper. | Choose it for current library docs. SkillSlice deliberately runs offline and ships local guidance, not live docs or legal text. |
| [RTK](https://github.com/rtk-ai/rtk/blob/develop/docs/usage/FEATURES.md) | Filters terminal command output and supports recovery of original command output under documented conditions. | It optimizes a different part of context and can coexist with SkillSlice. Do not compare claimed savings percentages directly. |
| [LLMLingua](https://github.com/microsoft/LLMLingua/blob/main/llmlingua/prompt_compressor.py) | Compresses within a prompt via a learned compressor; its implementation supports token-level selection. | SkillSlice keeps selected cards intact, records dependencies, and fails visibly when a required bundle cannot fit. It does not claim to match model-based compression. |

## Closest overlaps

- [Kitbash](https://github.com/singhharsh1708/kitbash) already has cross-client
  compilation, strict budget checks and CI drift detection.
- [Agent Plugin Compiler](https://agent-plugin-compiler.phamtunglam.com/guide/skill-graph)
  already compiles transitive skill dependencies from a manifest.
- [skillsync](https://github.com/nordsym/skillsync#catalog-budgets-and-profiles)
  already supports multi-client skill sync, CI drift and catalog budgets.

Our narrower claim is a small offline release gate for dependency-complete
workflow snapshots, with optional on-demand delivery. No head-to-head win
on install time, accuracy, or prompt cost is established.

## Evidence we still need

- Let independent testers choose candidate skills or the profile from a brief,
  then label necessary cards without seeing output. Include cases where a
  fitting profile does not exist or the user's intent is ambiguous.
- Compare tag selection, profiles and manual/native staged loading. Count
  discovery results, tool schema, call arguments, context output and failed
  calls. Measure complete dependency coverage and avoid output-quality claims
  until actual answer evaluations are run.
- Test installations in Codex, Claude Code and Gemini CLI with their own
  configurations. The shared stdio integration test is not certification of
  every client's settings, tool serialization or pricing.
