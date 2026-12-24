# A count on 15 public skills

The question: how much text does an agent load if a public set of skills is in
one file, as it was published, and after SkillSlice built it?

This counts text. It does not measure whether the agent works better.

## Result

| Skill | Cards with everything required | Published SKILL.md | Built by SkillSlice |
|---|---:|---:|---:|
| brainstorming | 1 | 17,707 | 17,760 |
| diagnosing-superpowers | 1 | 6,958 | 7,028 |
| dispatching-parallel-agents | 1 | 6,078 | 6,147 |
| executing-plans | 3 | 19,928 | 32,859, refused: over 32,768 |
| finishing-a-development-branch | 1 | 11,376 | 11,448 |
| receiving-code-review | 1 | 6,203 | 6,266 |
| requesting-code-review | 1 | 2,522 | 2,586 |
| subagent-driven-development | 1 | 19,980 | 20,049 |
| systematic-debugging | 1 | 9,536 | 9,598 |
| test-driven-development | 1 | 9,578 | 9,643 |
| using-git-worktrees | 1 | 8,671 | 8,732 |
| using-superpowers | 1 | 3,192 | 3,251 |
| verification-before-completion | 1 | 3,646 | 3,718 |
| writing-plans | 5 | 10,307 | 62,841, refused: over 32,768 |
| writing-skills | 2 | 16,760 | 26,292 |

All 15 skills in one file: 149,794 bytes.
Names and descriptions, present in every session: 2,681 bytes.
One skill and the descriptions, median of the 13 that were built:
- as published: 11,352 bytes (92% less than the one file)
- built by SkillSlice: 11,413 bytes (92% less than the one file)

- **The saving is not from SkillSlice.** The set was already split into skills.
  A built file with one card is 53 to 72 bytes larger than the published one,
  because of the headings that SkillSlice adds.
- **What it adds is completeness, for one skill in this set.** `writing-skills`
  says that `test-driven-development` is required. The published file leaves it
  to the agent to open the second one. The built file contains both.
- **Two of the 15 cannot be built.** With everything they require,
  `executing-plans` and `writing-plans` are over the limit of 32 KiB, and
  SkillSlice refuses them. `writing-plans` in fact names two alternatives, and
  `requires` cannot say "one of these".

To repeat it, from the root of this repository. It needs no model:

```sh
python -m pip install .
git clone https://github.com/obra/superpowers
git -C superpowers checkout 522986dabe61efd8bee711a6ffe30df679cf6195
python scripts/measure_public_skills.py superpowers
```

## Method

- The set is [obra/superpowers](https://github.com/obra/superpowers) (MIT) at a
  fixed commit. The script reads the 15 `SKILL.md` files as text and runs
  nothing from that repository. Its texts are not copied into this one.
- Each published skill becomes one card, without its header, and one profile
  with the published description.
- A card requires another one if a line with the word `REQUIRED` names it as
  `superpowers:name`. Other mentions are not counted: the skills name each other
  in circles, and SkillSlice refuses a circle.
- "One file" is all 15 cards. The two medians add the names and descriptions of
  all skills to one `SKILL.md`. The two refused skills are left out of both.

## Limits

- One set, chosen because its licence is free and its skills name each other.
  Another set gives other numbers.
- A session that uses several skills loads more, and with SkillSlice a card that
  two skills require is loaded twice.
- Scripts and further documents beside the published `SKILL.md` are not counted.
  SkillSlice does not carry them along, so the built files are not a replacement
  for this set.

## What the first use showed

The set was first moved into cards by hand, following the README. This is what
went wrong before version 0.15.0:

1. 5 of the 15 descriptions were refused, because the limit was 180 characters.
   The [specification](https://agentskills.io/specification) allows 1,024.
2. A `SKILL.md` copied as a card kept its old header in the middle of the new
   skill, and `audit` said that all was well.
3. `audit` said `"ok": true` for a profile that `export` then refused as too large.
4. Links to files beside the old `SKILL.md` stopped working without a word.
5. On Linux and macOS the `mkdir` command in an error message failed if more than
   one directory was missing.
