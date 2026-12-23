# Token budgets with a local tokenizer.json

Question: with `--tokenizer`, does the output really fit the given number of
tokens, even though token counts of separate parts do not add up?

Yes. Every check encodes the **complete final text once**: the context body
for `plan`, `render` and `compare`, and the whole `SKILL.md` (front matter
included) for `export`, `verify-native` and `explain --native`. If a required
profile and its dependencies do not fit, the command exits 2 (1 for `explain`,
which prints only sizes) and prints no partial text or file.

Commands with `--tokenizer`: `plan`, `render`, `compare`, `export`,
`verify-native`, `explain`, and the MCP commands `serve`, `setup` and `doctor`.
`verify-suite` has no token mode: its inventory budgets are UTF-8 bytes.

## Reproduce in one command

```sh
python -m pip install '.[tokens]'
python scripts/token_boundary_demo.py
```

Expected output (no download, no model or API call):

```text
1. Plan body, tokenizer split.json
   parts [22, 11, 10] sum 43 | whole text, one encoding: 47
   plan --budget 43: exit 2, blocked, no output
   plan --budget 46: exit 2, blocked, no output
   plan --budget 47: exit 0, spent 47
2. Native SKILL.md, tokenizer merge.json
   body alone 49 tokens | whole SKILL.md 28 tokens
   export --budget 27: exit 2, blocked, no output
   export --budget 28: exit 0, 28 tokens written
```

The demo builds two synthetic tokenizers. In the first, the header and two
cards cost 22 + 11 + 10 = 43 tokens separately but 47 together, because a
token spanning a section boundary breaks the next heading token. A planner
that summed parts would accept budget 43 and overflow; SkillSlice blocks
every budget below 47. In the
second, the front matter and the context header merge into one token, so the
`SKILL.md` costs fewer tokens than its body alone. Export accepts exactly the
size `explain --native` reports. In 0.14.0 export also demanded that the
body alone fit, so it refused this file although it fit (it never emitted a
file that did not). Even an ordinary BPE is not additive: with merges `a+b`,
`b+c`, `bc+d`, the strings `a` and `bcd` are one token each, but `abcd` is three.

`tests/test_token_budget.py` repeats this on 16 seeded dependency graphs with
Cyrillic, Kazakh, emoji, CRLF and blank lines, using a BPE trained locally on
synthetic text and three such tokenizers, at budgets T-1, T and T+1. Its
reference count is one `tokenizers` encoding of the final text; it never asks
the planner for a size. Broken, missing or non-tokenizer files and a missing
`tokens` extra exit 2 with no output.

## What a token count here is not

- It is the count of **this tokenizer.json** on **this text**, without special
  tokens. Use the tokenizer of the model you target; another one counts
  differently.
- It is not provider billing. A request adds a system prompt, chat template
  and role tokens, tool definitions, the rest of the conversation and the
  answer, and providers may count cached input or use their own server-side
  tokenizer. Read actual usage from the client or provider's response.
- Through MCP, the budget covers the returned context text. The optional
  `Digest:` line (`have="new"`) and protocol framing are outside it. MCP token
  mode is not covered by the boundary tests above.
