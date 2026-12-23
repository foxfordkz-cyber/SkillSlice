# How much text an agent loads for ten tasks

The question: a team can put all its rules in one file that the agent always
reads (`AGENTS.md`, `CLAUDE.md`), or build one skill for each kind of work.
How much text does the agent read in both cases?

This counts text. It does not measure whether the agent works better, faster
or cheaper.

## Result

<!-- table: begin -->
All rules in one file: 8,240 bytes for every task. With skills: 672 to 5,905, median 3,028 (63% less).

| Task | Skills it loads | One file | With skills | Less | Cards by hand |
|---|---|---:|---:|---:|---:|
| Add GET /parcels with a status filter and pages. | api-endpoint, schema-change | 8,240 | 5,905 | 28% | 3,196 |
| PATCH /parcels/{id}/status answers 500 for an unknown status. Return a proper error. | api-endpoint | 8,240 | 3,852 | 53% | 1,253 |
| Add a nullable column delivery_window to parcels. | schema-change | 8,240 | 2,725 | 67% | 759 |
| Fill delivery_window for the old rows. | schema-change | 8,240 | 2,725 | 67% | 1,341 |
| Add weight_grams to the table and return it from GET /parcels/{id}. | schema-change, api-endpoint | 8,240 | 5,905 | 28% | 2,555 |
| The delivery email is sent twice after a worker restart. Fix it. | background-job | 8,240 | 3,332 | 60% | 2,546 |
| Receive delivery events from a new courier by webhook. | courier-integration | 8,240 | 5,381 | 35% | 3,876 |
| Release the new parcel status together with its migration. | release | 8,240 | 2,715 | 67% | 1,933 |
| Update httpx to the next minor version. | dependency-update | 8,240 | 1,895 | 77% | 1,111 |
| Fix a typo in the README. | none | 8,240 | 672 | 92% | 0 |

Names and descriptions of all skills, present in every task: 672 bytes.
A session that loads all 6 skills: 16,540 bytes, 2.0 times the one file.
<!-- table: end -->

To repeat it, from the root of the repository. The script uses no model and no
network:

```sh
python -m pip install .
python scripts/measure_tasks.py
```

CI runs the same script with `--check` and fails if this table is not what the
script counts.

The unit is UTF-8 bytes, because everybody can count them. A tokenizer gives
almost the same share. This was run once, on 2026-12-23, and CI does not repeat
it because the file has to be downloaded:

```sh
python -m pip install ".[tokens]"
curl -L -o tokenizer.json https://huggingface.co/Qwen/Qwen2.5-Coder-0.5B-Instruct/resolve/ea3f2471cf1b1f0db85067f1ef93848e38e88c25/tokenizer.json
python scripts/measure_tasks.py --tokenizer tokenizer.json
```

All rules in one file: 2,038 tokens for every task. With skills: 155 to 1,438,
median 726 (64% less).

## Method

- **One file** is the text of all 13 cards. It is loaded for every task.
- **With skills** is the name and the description of all six skills, which a
  client shows in every session, plus the complete `SKILL.md` of each skill
  that the task uses. This is how the
  [Agent Skills specification](https://agentskills.io/specification#progressive-disclosure)
  describes loading. If two skills contain the same card, it counts twice.
- **Cards by hand** is only the cards that the task needs, with the cards they
  require. A person who knows all the rules could paste them. No tool can load
  less without leaving out a rule.
- The skills and the needed cards of each task are in [`tasks.json`](tasks.json).
  The script stops with an error if the skills of a task do not contain every
  card that the task needs, so a small number cannot come from a missing rule.

## Limits

- **The choice of the skill is assumed, not measured.** `tasks.json` says which
  skills a task uses. A real agent can choose a wrong one, choose too many, or
  choose none and then work without the rules.
- One author wrote the rules, the skills and the tasks for this example. Another
  team gets other numbers. Run `skillslice compare` on your own rules.
- The saving becomes smaller with each skill in the same session. Common cards
  repeat, so a session that loads all the skills reads more than the one file.
- The rules here are short. For a team with one page of rules, one file is
  simpler.
- Clients add their own text around a skill, and they differ: Codex CLI since
  0.176.0 [lists skills without the description](https://developers.openai.com/codex/skills).
  The system prompt, the code, the conversation and prompt caching are not
  counted. This is not a price.
