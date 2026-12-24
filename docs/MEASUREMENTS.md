# Measurements

The newest count is [text loaded for ten tasks of an example
team](../examples/parcel-team/MEASUREMENT.md), which CI repeats, and the count
on [15 public skills](PUBLIC_SKILLS.md). The sections below are older and use
the bundled cards.

## Initial context-size measurement

Reference: render all 12 cards shipped in 0.1–0.4 including their headers. Candidate:
render only the selected cards and their required dependencies. Both outputs
use the same formatting, comparison unit, pack and code. The example measures
the size of the context block, not API costs, latency or answer quality.

```sh
skillslice compare --bundled extended --tag api --tag quality --budget 1100
```

Today the command selects the same three cards with 954 bytes, but its `load_all`
is larger than the reference below: the catalog has grown from 12 to 100 cards.

Reference 3,877 UTF-8 bytes; selected API, testing and CI cards 954 bytes
(2,923 fewer, 75.4%). The review card did not fit the budget and was reported
as omitted. The 12-card baseline is deliberately exhaustive; an already
curated baseline could make the reduction much smaller. The optional
local-tokenizer code path was tested with a test tokenizer, not a production
provider's tokenizer or transcript. No real token-billing claim is made.

## MCP token benchmark (0.3.0)

Five scripted engineering tasks use one built-in pack. The harness connects
over real stdio, checks each result includes the designated essential skill
cards, and tokenizes actual returned MCP tool schemas, call arguments and
result envelopes with OpenAI's [tiktoken](https://github.com/openai/tiktoken).
It counts each serialized component separately; this is an observable payload
proxy, not the vendor's transcript, tokenizer mapping, billing, prefix cache,
or chat overhead. The first baseline is pasting all 12 raw cards without MCP.
The manual baseline is hand-selecting only the designated cards and their
dependencies, without MCP. Neither benchmark assesses model answer quality.

| Count | o200k_base | cl100k_base |
|---|---:|---:|
| Paste full pack, text only | 694 | 695 |
| Selected text, min–max | 120–300 | 120–302 |
| First call including both tool schemas, min–max | 464–656 | 448–642 |
| Median first-call reduction against full paste | 24.6% | 27.1% |
| Median repeat-refresh reduction vs resending context | 60.6% | 60.9% |

For example, API/testing used 174 tokens of selected text and 523 including
both schemas and a normal call on o200k_base; a manually curated selection
was only 118 because it omitted the extra CI card. Four manually curated
payloads tie the selected text and avoid protocol overhead. If you already
know the minimal cards, pasting them is cheaper. Adding the digest initially
has overhead; once the caller holds the earlier content, an identical refresh
costs 87 vs 221 tokens on this API/testing example (call+result). Avoid the
refresh entirely when you already know nothing changed. No claims are made
for Claude, Gemini, Astra, or their tool-context serializers specifically.

Reproduce, optionally caching public tiktoken encoding vocabularies before
an offline run (the benchmark can fetch those public vocabularies on first
use, but never sends skill text to a service):

```sh
python -m pip install '.[benchmark]'
python scripts/benchmark_tokens.py > token-benchmark.json
```

The [0.3 captured JSON](token-benchmark-0.3.json) has exact per-case counts.

## Smaller MCP surface (0.4.0)

The same benchmark, pack, selected text and tasks now use one read-only MCP
tool: an empty call lists metadata; a call with selectors reads the requested
context. The hand-written input schema removes duplicate field-label metadata;
the server checks bounds and emits compact, non-echoing validation errors.
The earlier two-tool sample is preserved in [0.3 JSON](token-benchmark-0.3.json).

| Same workload | o200k_base 0.3 → 0.4 | cl100k_base 0.3 → 0.4 |
|---|---:|---:|
| Tool definitions only | 302 → 148 | 287 → 140 |
| API/testing first call incl. definitions | 523 → 369 | 507 → 360 |
| Median first-call reduction vs pasting all cards | 24.6% → 46.8% | 27.1% → 48.2% |
| Median reduction for identical refresh | 60.6% → 60.6% | 60.9% → 60.9% |

The numbers count serialized definitions and observed request/result payloads,
not vendor-specific chat overhead or billing. Clients cached or already
configured with tool definitions can see a different benefit. The optional
metadata list call is not included; if used, count its extra payload. Against
manually selected cards, protocol overhead can still outweigh any savings.

[0.4 captured JSON](token-benchmark-0.4.json) has the current per-case counts.

## 100-card pack (0.5.0)

Nine scripted calls across engineering, medical-data workflows, legal source
research and writing. A full paste of the 100 cards uses 5,463 tokens with
o200k_base or 5,672 with cl100k_base. Suggested context remains targeted; the
medical-fixtures example uses 176/178 tokens of selected text, or 412/403
including the registered tool definition and a call/result. A separate
medical-catalog discovery result is 128/130 tokens (plus its call arguments).
The Kazakh writing pair uses 193/319 tokens of selected text, or 430/545
including MCP metadata. These numbers do not generalize across tokenizers;
the same Kazakh text is notably larger under cl100k_base.

The median reduction against pasting **all 100 cards** is 92.5%/93.0%.
That full-paste baseline is intentionally expansive. It is not comparable
with the earlier 12-card percentage and is not a cost or answer-quality claim.
Against already-selected cards the MCP overhead can make it larger.
See [0.5 JSON](token-benchmark.json) for exact results and optional cache counts.

## Named workflow QA (0.6.0)

A profile is a named set of mandatory cards. It must include the full transitive
dependencies under the specified budget; it cannot silently return part of
the profile. Tags can still add optional material after the profile is retained.
This is tested as a workflow contract, not automatic natural-language intent
recognition or clinical/legal correctness.

| Fixed QA set | Tag-only selection | Named profile | Manually selected exact IDs |
|---|---:|---:|---:|
| Sufficient-budget cases with full required coverage | 6/8 | 8/8 | 8/8 |
| Insufficient-budget case where no partial result was returned | 0/1 | 1/1 | 1/1 |

At the exact same byte cap, tag-only selection skipped the required card in
two cases: a compatible migration and tenant-log review. The 700-byte legal
review case needs 771 bytes; profiles and manual exact selection returned no
text rather than substitute another checklist. Profile text was byte-identical
in size to manually selecting the exact required IDs on all eight positive
cases, not cheaper than a skilled user who already knows them. The benchmark
asserts deterministic, synthetic fixture coverage with predeclared names; it
does not measure discovery quality or include MCP protocol costs in those
numbers. For cost comparisons see [related projects](RELATED_PROJECTS.md).

Run after installation: `python scripts/benchmark_profiles.py`. Per-case
evidence: [profile-benchmark.json](profile-benchmark.json).

## Advisory routing pilot (0.7.0)

The opt-in query selects a suggestion only, never tool permissions or skill
text. It counts independent lexical signals per named workflow across
English, Russian and Kazakh. One matching group is not enough; multiple
qualifying workflows are also treated as ambiguous. Explicitly excluded clauses
using supported patterns are ignored. This is not a language model, semantic
understanding, or a substitute for choosing a known profile when stakes are high.

On a same-author fixed 24-prompt pilot (12 positives, 12 ambiguous/unrelated),
both the one-signal diagnostic and the conservative rule suggested the
expected profile on 12/12 positives. False suggestions on negatives fell
from 6/12 to 0/12. On a separate small six-example challenge the pure
two-signal rule suggested a profile on all three tested negated requests;
excluding explicit clauses fixed all three known failures. Both versions still
missed two positive paraphrases outside the dictionary. The negation fix was
checked on these observed failures and is not an independent holdout. Additional
paraphrases, conditional language, negation forms, and user trials are needed.

Details: [primary pilot](routing-benchmark.json), [challenge](routing-edge-cases.json).
Reproduce with `python scripts/benchmark_routing.py` and
`python scripts/benchmark_routing.py --fixture examples/routing-edge-cases.json`.
An extra discovery call may cost more tokens than selecting a known profile
directly. No end-to-end provider savings or clinical/legal accuracy measured here.

## Standalone Agent Skills export (0.9.0)

Profiles can be compiled into ordinary SKILL.md files including all
dependencies and minimal YAML metadata. The compiled medical-data profile
is 251 tokens with o200k_base; the identical body without YAML was 224,
and the first MCP call with the registered tool schema was 491 on the earlier
0.8 transport (unchanged in this experiment). This compares observable content
and MCP components, not a native client's complete assembled prompt or cost.
If a known profile is all a team needs, native export avoids launching a server.
Keep MCP when browsing, switching profiles, or using current local pack state.

The three example files were discovered by a clean Codex app-server skills/list
call in a disposable local workspace. This was a discovery check, not a model
task run or a Claude/Gemini test. The complete-file budget, exact generated
body, and no-overwrite behavior are checked in unit tests.

## Project instructions (0.10.0)

The reusable AGENTS.md/CLAUDE.md/GEMINI.md bootstrap text is 641 UTF-8 bytes
and 133 o200k_base tokens, before host wrappers. The 240-token companion
SKILL.md is optional and the 100-card catalog is not embedded. The generator
can produce the guide without loading any pack; its optional output takes a
new path only and will not replace project instructions. Client markdown
discovery depends on the client/version. A Codex assembled-prompt inspection
was blocked by the isolated host's socket permissions in this test environment,
so the counts refer to the emitted file, not a verified client injection.

## 0.14: declarative packs and scale

Default pack: 15 concrete backend policy cards and five profiles. The previous
100-card broad pack remains an opt-in example and is used explicitly by the
historical benchmarks above. These measurements make no model-quality claims.

The local synthetic scale benchmark separates manifest load from planning and
checks the digest and selected IDs against a non-optimized byte-count proxy.
At an 8,192-byte budget, 0.13 accepted 128 entries but rejected the tested 500
and 2,000-card manifests; 0.14 accepts all three. On the same broad 128-card
fixture, planning median changed from 5.87 ms to 4.42 ms with the same digest.
At 2,000 cards and 1,984 matches, median was about 71 ms in this run.
This is a warm local filesystem, five repeats, and synthetic text, not
production or API latency. The separate 32 KiB card-file cap still holds.
A generic counting proxy still receives full candidates; exact tokenizer
counts remain non-additive and are not advertised as accelerated.

See [before](pack-scale-0.13.json) and [after](pack-scale-0.14.json).
Reproduce: `python scripts/benchmark_pack_scale.py`.

## 0.14: paired local model pilot

See the [protocol, results and limitations](../eval/README.md#recorded-run),
and the [45 raw outputs](../eval/backend-results-qwen05.json). This pilot
reports policy phrase matching, not correctness of code-review advice.
