# Paired local model evaluation

This experiment evaluates fictional backend-policy recall and recommendation
structure, not whether an application is secure or production-ready. It has
15 prewritten tasks across five default backend profiles and 30 binary
regex rubric checks. Freeze task and rubric before generation; the run
records the fixture SHA-256. A high score is still a rubric proxy. Inspect
a sample of failures and passes for false negatives or copying.

All three modes use the same model revision, English task, chat template,
system message, CPU, and greedy generation budget:

- **none:** no team context.
- **full pack:** all 15 backend cards.
- **selected profile:** the preselected profile for that task, with all
  mandatory dependencies. This measures delivery quality, not automatic
  profile discovery.

Order rotates by case. The runner warms up on a separate question, resets
requests between prompts, does not cache prefix state across modes and
does not truncate prompt context to make one mode fit. Counts are from the
evaluated model's tokenizer, not an API bill. Timing covers generate on CPU
only, not startup/download, MCP tool discovery or dataset loading.

## Reproduction

Install this project alongside compatible Python PyTorch/Transformers.
Download the public Qwen model snapshot from its official release, using
only model configuration, tokenizer and safetensors files; use the following
pinned ID before changing any fixture. Do not include model weights in the
source archive.

```sh
python eval/run_local.py \
  --model-dir /path/to/local/snapshot \
  --model-id Qwen/Qwen2.5-Coder-0.5B-Instruct \
  --revision ea3f2471cf1b1f0db85067f1ef93848e38e88c25 \
  --threads 2 --max-new-tokens 96 --output eval/results.json
```

This runner uses local files only and disallows model-supplied executable code.
Use the repository defaults for the fixture and pack. It writes a new result
file rather than replacing an existing result. If interrupted before results
are written, an incomplete process is not a completed eval.

## Recorded run

Qwen2.5-Coder-0.5B-Instruct, pinned revision above. PyTorch 2.14.0+cpu,
Transformers 5.16.1, float32 on one CPU host, two Torch threads. Complete
45-generation run, with 15 paired cases per mode.

| Mode | Rubric matches / 30 | Both checks / 15 | Median input tokens | Median output tokens (incl. EOS) | Median generate time | Hit 96-token output cap / 15 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| No context | 1 | 0 | 83 | 96 | 14.77 s | 8 |
| Full 15-card pack | 5 | 2 | 1,016 | 96 | 20.59 s | 12 |
| Preselected profile | 10 | 3 | 349 | 96 | 16.50 s | 14 |

The selected profile had 65.6% fewer median input tokens than the full pack on
this host and tokenizer. It was slower and used more input tokens than no
context. Token totals include the system and task prompts, but no MCP overhead
or provider prompt caching. Times include generation and model prefill, but no
MCP call or service overhead. The profiles were preselected rather than routed.

The regex is a weak proxy by design. For example, the no-context response to
`redis-commit` matched the outage authorization check despite recommending
disabling checks during the outage; the selected response matched by echoing
the scenario. On `ddl-routine-locks`, both context modes matched the two
timeout values by listing policy text, but the matches do not establish a
correct or complete review. The selected answer on `api-key-reuse` copied
unrelated cards and cut off without addressing the conflicting payload.
These were spot checks, not a human regrade. The original regex was not
retuned after seeing answers. Most selected outputs hit the length cap.
No conclusion about better code review, production quality, or generalized
token savings follows from this small synthetic pilot.

- [Frozen tasks and rubric](backend_tasks.json), SHA-256 `b611d95b435b6245fae281f5c059beaf7bf6bac120aead666564bd456bf82e7b`.
- [Raw answers, timings and scoring](backend-results-qwen05.json), SHA-256 `72a2c900420b5d87d0b337988da403b875ce36d644ef8e7f6e00547fd9c1090c`.
