# Examples

[`parcel-team/`](parcel-team/README.md) is a complete example: the rules of an
invented backend team, the skills built from them, and a count of the text that
an agent loads. The other files here are inputs of the
[measurements](../docs/MEASUREMENTS.md) and of the optional writing cards.

## Writing examples

The 12 JSONL pairs are original synthetic examples, not scraped posts or
records of what real accounts said. They cover technical forums, video
comments, short social posts, and private chat in English, Russian and Kazakh.
Schemas: locale, format, a stilted draft, a concise rewrite, and origin.

The rule is to preserve the user's facts and intent. Do not add concrete details unless the user supplied them or they are verified.
No AI-detector guarantees, fake reviews, impersonation, or bulk social posting.
If you build a custom pack from examples, use text you own or have permission
to reuse, strip identifiers, and retain permission/source metadata outside
the prompt. SkillSlice does not fetch social media; one locale's small sample
is loaded only when selected, not the whole corpus.
