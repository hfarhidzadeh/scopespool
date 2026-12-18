# EverMemBench retrieval with a semantic embedder: pre-registration

**Approved by the project owner on 2026-12-18, before the first recorded run,**
as drafted: readings A, C and D (no fourth reading), control C3 with the
thresholds above, and sentence-transformers 3.4.1 (with transformers 4.46.3,
torch 2.2.2, NumPy 1.26.4, Python 3.11.0, the versions of the recorded MiniLM
audience run). Draft dated 2026-12-17.

## Question

The [approved retrieval run](evermembench.md#retrieval-experiment) found that
the n-gram hybrid lowered all-required@10 by 0.019 against lexical search. The
n-gram embedder matches spelling, not meaning. Does a semantic model
(`all-MiniLM-L6-v2`, through `SentenceTransformerEmbedder`) behave differently?

## Unchanged from the approved rule

Data, five pinned topics, one store per topic, the full question as the query,
limit 10 and no `record_access`; eligibility (questions with at most ten
required groups, 2,212 of 2,400); the three measures (all-required@10, group
coverage@10, first-hit reciprocal rank); cohorts, prefix and span tables;
controls C0 (canary), C1 (oracle) and C2 (shuffled topic, lexical, at most 0.02
all-required and 0.10 coverage); paired bootstrap (10,000 resamples, 95%) and
sign-flip test; Holm adjustment at 0.05. Decision classes are as before:
"helps" (adjusted p < 0.05 and mean > 0, i.e. benefit), "hurts" (adjusted
p < 0.05 and mean < 0, i.e. harm), otherwise "no clear effect"; any failed
control makes the run "inconclusive". The default run and its text are
untouched.

## Changes, and why

- **Embedder.** `--embedder minilm` (alias of `--hybrid minilm`), model
  `sentence-transformers/all-MiniLM-L6-v2`, `min_similarity` 0.3, CPU, offline.
- **Configurations.** The four approved ones, with MiniLM as the hybrid, plus
  an `ngram` configuration (n-gram hybrid, links off) so both hybrids are paired
  on the same questions within one run. This avoids pairing against the earlier
  report across code and interpreter versions.
- **Readings (family of three, Holm at 0.05), all on all-required@10:**
  A MiniLM hybrid minus lexical; C MiniLM hybrid with links minus MiniLM hybrid
  (links with MiniLM); D MiniLM hybrid minus n-gram hybrid. The lexical-links
  reading B was already decided and is not retested; lexical+links stays in the
  tables.
- **New control C3.** The shuffled-topic search repeated through the MiniLM
  hybrid, with the same limits as C2 (at most 0.02 and 0.10). C2 uses lexical
  search and cannot show that a semantic ranker is free of cross-topic leakage;
  the n-gram precedent (a separate shuffled control) is made part of the rule.
- **Provenance.** The report records the model name, a SHA-256 of the loaded
  weights, tokenizer and config, versions of sentence-transformers,
  transformers, torch and numpy, device, max sequence length (as the
  [audience MiniLM report](../experiments/results/evermembench_audience_minilm.md)
  does) and elapsed seconds. The checkpoint identity includes provenance, and
  the run aborts if the model changes mid-run.

## Feasibility on synthetic data

`tests/test_evermembench_retrieval.py` (class `MiniLMTests`, deterministic
stand-in embedder, no model downloaded) shows:

- C0, C1, C2 and C3 all pass when topics have distinct content and dates, and
  none of the three readings is inconclusive.
- C2 and C3 both fail when topics share content (planted fault); C1 fails when
  the oracle is broken; C3 fails when the hybrid is made to leak across topics
  while C2 still passes, so C3 detects what C2 cannot.
- A lesson the first draft taught: with a store no bigger than about the top
  10 and identical date|group|index keys across topics, C3 failed by chance
  (0.8). That is an artefact of tiny fixtures; the real stores hold about 10,000
  messages each (51,023 in total), so the chance floor per cited group is near
  top-10/10,000 = 0.001, consistent with the n-gram shuffled control (0.0000 and
  0.0083). It is still unproven for MiniLM on real data: a real semantic model
  might exceed 0.10 coverage on generic chat. If it does, C3 fails and the run
  is inconclusive; the owner should accept that risk or relax C3 before approval.
- The default run is proven unchanged: the module docstring is pinned by
  SHA-256, the default configurations, thresholds, report keys and readings are
  asserted, and a side-by-side run of the previous script and this one on
  synthetic data gave identical JSON (apart from the source hash) and
  Markdown.

## Runtime estimate (unmeasured)

The recorded [MiniLM audience run](../experiments/results/evermembench_audience_minilm.json)
did not record elapsed time, and the n-gram retrieval report does not either, so
no timing can be derived from them. The only recorded MiniLM timing is 179.2 s
for the unrelated scale run in
`experiments/results/private_retention_scale_minilm_py39_note.md`. A rough,
assumption-based figure: 51,023 messages plus 2,400 questions are embedded once
per topic (the cache is shared across configurations), at an assumed 50 to 150
texts per second on this CPU, i.e. about 6 to 18 minutes; the five searches per
question over about 10,000 messages add search cost similar to the n-gram run,
which the project notes put at several hours on a loaded machine. Plan for
several hours, with `--workers 1` to keep the cached model single and
`OMP_NUM_THREADS=1`. The new report records `elapsed_seconds`, so the first
approved run fixes this number.

## Command after approval

```
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=1 \
  <minilm-venv>/bin/python -I experiments/evermembench_retrieval.py \
  --data /path/to/EverMemBench-Dynamic --embedder minilm --approved \
  --output experiments/results/evermembench_retrieval_minilm.json
```

The venv is built from `/usr/bin/python3` with torch 2.2.2, numpy below 2,
transformers 4.38 to 4.46 and sentence-transformers 2.7.0 (or the version the
owner prefers; it is recorded either way).

## Owner decisions (2026-12-18)

1. Family of three readings (A, C, D) approved; no fourth reading added.
2. Control C3 accepted with its drafted thresholds (at most 0.02 all-required@10
   and 0.10 coverage@10).
3. sentence-transformers pinned to 3.4.1, as in the audience run.
