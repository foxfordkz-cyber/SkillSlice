# Public out-of-domain checks

The runtime does not download datasets or send prompts to a provider. The
external benchmark uses two public, separately licensed sources for a
**negative control only**, not training or domain-specific accuracy.

- English and Russian: Amazon Science [MASSIVE](https://github.com/alexa/massive)
  (CC BY 4.0), test text from the
  [MTEB mirror](https://huggingface.co/datasets/mteb/amazon_massive_intent).
  General assistant utterances, so not assumed to be architecture, security,
  licensing, or medical-software requests.
- Kazakh: [FLEURS, Google Research](https://huggingface.co/datasets/google/fleurs),
  CC BY 4.0, pinned Kazakh test TSV. Evaluates written sentences from a speech
  benchmark, not agent instructions. Audio, gender, speaker/file metadata and
  original sentences are not included in this repository or output.

Use the filenames and exact SHA-256 values enforced by the script. For each
language exclude empty/oversized text, normalize duplicates per language,
and score only profile suggestions, not text quality or privacy compliance.
Any candidate matches should be reviewed before treating them as truly wrong.

```sh
mkdir -p .eval-public
curl -fL https://huggingface.co/datasets/mteb/amazon_massive_intent/resolve/main/test/en.json.gz -o .eval-public/en.json.gz
curl -fL https://huggingface.co/datasets/mteb/amazon_massive_intent/resolve/main/test/ru.json.gz -o .eval-public/ru.json.gz
curl -fL https://huggingface.co/datasets/google/fleurs/resolve/70bb2e84b976b7e960aa89f1c648e09c59f894dd/data/kk_kz/test.tsv -o .eval-public/kk.tsv
python scripts/benchmark_public_negatives.py .eval-public
```

The mirror's main-branch URLs may move; the runner refuses changed bytes.
Data retain their [CC BY 4.0 license](https://creativecommons.org/licenses/by/4.0/);
source code licensing does not relicense the datasets. The aggregate JSON is
separate from the local fetched files. We keep the data out of the source
archive. This is not a blind release acceptance gate: the initial run was used
to diagnose routing errors, and the same input was re-run after the fix.

## Result

After filtering duplicates we checked 6,232 texts: 2,970 English and 2,913
Russian MASSIVE utterances, and 349 Kazakh FLEURS transcripts. The previous
0.7 gate suggested the reliable-events profile seven times in Russian: six
calendar requests and one alarm. Generic repetition vocabulary was not
enough to distinguish calendar events from backend events.

Version 0.8 requires an additional software-domain cue for that one profile.
On the same data the seven observed false suggestions fell to zero; this is
a regression check, not an independent estimate after tuning. The synthetic
12-positive set still yielded 12 intended profiles, but colloquial edge cases
remain unresolved and an overly broad guard may reject valid backend requests.
CLI diagnostics now separate weak evidence, ambiguous matches and no match.
No profile is automatically loaded.

Aggregate files: [0.7 before](public-negative-benchmark-0.7.json) and
[0.8 replay](public-negative-benchmark.json). No models were trained.
