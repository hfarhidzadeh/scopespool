# Evaluation

Back to the [README](../../README.md). This page covers the synthetic evaluation and the LongMemEval experiments.

## Evaluation

```bash
scopespool eval eval/synthetic_set.json
scopespool --embedder ngram eval eval/synthetic_set.json
scopespool --embedder sentence-transformers eval eval/synthetic_set.json --json
```

An evaluation set is a JSON file with `memories` (key → content and kind),
`links`, `queries` (each with its `relevant` memory keys and free-form
`tags`), and optional `prune` cases with expected `keep`/`prune` outcomes. See
[eval/synthetic_set.json](../../eval/synthetic_set.json). Tags are free-form
except `all`, which names the overall score. The file is validated before
use, and errors name the offending field.

To test knowledge updates, a set can also list:

- `updates`: `{"old": key, "new": key}` pairs, each meaning the new memory
  replaces the old one. The new memory must be listed after the old one.
  Updates are applied after the links, in every configuration.
- `stale` on a query: memories that hold an outdated answer. The report then
  adds a "stale first" column: the share of queries where an outdated memory
  ranks above every current one.

Links may use any relation except `supersedes`; list replacements under
`updates` instead, so that they apply to every configuration and not only to
the ones that use links.

A `.jsonl` file holds a suite: one evaluation set per line, each searched in
its own store, with metrics pooled over all queries. Use this when every
question has its own memories, as in LongMemEval.

The report gives recall@k (default k = 3) and MRR@10 overall and recall per
tag for each configuration. Each mechanism is paired with a negative control
that keeps its shape but removes its signal, averaged over random seeds
(`--seeds`, default 20):

| Mechanism | Treatment | Negative control |
| --- | --- | --- |
| graph hop | lexical + graph | each link moved to a memory its source is not linked to |
| vector retrieval | lexical + vector | each memory embedded as if it were a different memory |

The combined configuration (lexical + vector + graph) has no control of its
own. A mechanism is only supported when it beats both the configuration
without it and its control. Beating the control alone is a weak bar: wrong
vectors push relevant memories down, so the permuted-vector control scores
below plain lexical search on MRR (0.35–0.36 against 0.50 on the synthetic
set). The report also lists the queries the fullest configuration missed,
and for pruning shows each case's score, outcome and label.

Results on the synthetic set (recall@3, version 0.2.0; MiniLM run with
sentence-transformers 2.7.0 and torch 2.2.2; controls averaged over 20 seeds):

| Configuration | needs_link | direct | word_form | paraphrase | all 12 |
| --- | --- | --- | --- | --- | --- |
| lexical | 0.50 | 1.00 | 0.00 | 0.00 | 0.38 |
| lexical + graph | 1.00 | 1.00 | 0.00 | 0.00 | 0.50 |
| lexical + graph, wrong links *(control)* | 0.50 | 1.00 | 0.00 | 0.00 | 0.38 |
| lexical + n-gram vectors | 0.50 | 1.00 | 1.00 | 0.00 | 0.62 |
| lexical + n-gram vectors, permuted *(control)* | 0.54 | 1.00 | 0.00 | 0.03 | 0.39 |
| lexical + MiniLM vectors | 0.67 | 1.00 | 1.00 | 1.00 | 0.92 |
| lexical + MiniLM vectors, permuted *(control)* | 0.54 | 1.00 | 0.00 | 0.00 | 0.39 |
| lexical + MiniLM vectors + graph | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |

Pruning matches all 7 labelled cases.

The MiniLM paraphrase score is fragile. For two of the three paraphrase
queries, the relevant memory's similarity is 0.31 or 0.32, just above the 0.3
threshold. For "preferred reply length" an irrelevant memory scores higher
(0.33) and ranks first; the query only counts as answered because recall@3 has
room for both. Only "accessible chart colours" is a clear match (0.52 against
0.16 for the best irrelevant memory). A threshold of 0.33 would lose both weak
queries.

**Read these numbers as mechanism checks, not performance.** The set is
synthetic, it was written alongside the code, and each tag has only three
queries. The `needs_link`, `word_form` and `paraphrase` queries were built so
that word overlap alone cannot answer them. The results show that each
mechanism does what it is meant to do and that its control does not. They do
not show that any configuration helps on real agent conversations.

To measure that, use a public benchmark such as LongMemEval (below), or build
a set from real (non-patient) agent sessions: write the memories, decide which
ones each query should retrieve, and tag queries by the question you want
answered. Review the labels before trusting any number.

## LongMemEval: knowledge updates

**Provisional results, not settled findings.** The November 19, 2026
[review of all 70 labels](../longmemeval_label_review.md) found category,
evidence, and update-semantics issues. The numbers below describe the original
labels and conversion; they need a corrected conversion and new runs before
being used as research conclusions.

[LongMemEval](https://arxiv.org/abs/2410.10813) (Wu et al., ICLR 2025; MIT
licence) is a public benchmark of long chat histories with questions about
them. It contains no patient data. ScopeSpool converts it into evaluation suites:

```bash
mkdir -p data/longmemeval
curl -L -o data/longmemeval/longmemeval_s_cleaned.json \
  https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned/resolve/main/longmemeval_s_cleaned.json
PYTHONPATH=src python -m dynmemory.longmemeval data/longmemeval/longmemeval_s_cleaned.json \
  --labels eval/longmemeval_knowledge_update_labels.json \
  --out data/longmemeval/knowledge_update.jsonl
scopespool --link-carryover topic eval data/longmemeval/knowledge_update.jsonl
```

The download is 277 MB. Each question becomes one evaluation set: the user's
turns (oldest first) as memories, a link between consecutive user turns of a
session, and the question with its evidence turns as relevant. For
knowledge-update questions, the older version of the fact is listed as stale
and an update records that the newer turn replaces it. Those updates come
from the benchmark's evidence labels. The original experiment called them an
oracle, but the review found that evidence order does not always establish
supersession. They are a benchmark-derived heuristic requiring correction.

The newest evidence is not always the answer: some questions ask for the
previous value or need both. The labels file gives each update question a
category, and the converter follows it. The labels were written by an AI model.
A second AI review is recorded for every label in
[the review ledger](../../eval/longmemeval_knowledge_update_label_review.json).
The original categories are preserved to reproduce the existing results;
recommended changes and unresolved conversion issues are recorded separately.

[experiments/longmemeval_knowledge_update.py](../../experiments/longmemeval_knowledge_update.py)
compares the three link options with negative and positive controls and a
decision rule fixed before it ran. The full write-up is in
[experiments/results/longmemeval_knowledge_update.md](../../experiments/results/longmemeval_knowledge_update.md).
In the historical runs on the 50 questions originally labelled “current”:

- **Recognising updates matters most.** With the oracle updates, the current
  answer's MRR rose from 0.56 to 0.72. Without them, the outdated answer
  ranked first in 38% of questions (54% with MiniLM).
- **Carrying links over helped, but not because of what the links say.**
  Topic beat keep by +0.020 with lexical search (p = 0.06) and by +0.110 with
  MiniLM (p = 0.003). Random links gave most of that gain: under keep, an
  updated memory loses its predecessor's links. By the pre-set rule this is
  no benefit, so automatic link extraction was not tried.
- **Archiving old versions has a cost.** On the 15 questions about a past
  value or both values, MRR fell from 0.53 to 0.24.
- **MiniLM at its default settings lowered MRR** compared with lexical search
  alone (0.63 against 0.72).

## LongMemEval: required evidence and supersession (version 3, provisional)

The [label review](../longmemeval_label_review.md) found that the converter
used the order of the evidence turns to decide which facts replace older ones, and
scored a question by its first relevant hit. Both are wrong for some questions: a
coin count that is *added to* is not replaced, two trips are not versions of one
fact, and a question that needs two pieces of evidence is not answered by finding one.

`dynmemory.longmemeval_v3` gives each question two annotations. **Required groups**
say which evidence the answer needs (all groups, and any one turn of a group).
**Supersession** says whether a newer turn replaces an older one (`supersedes`),
adds to it (`adds_to`) or is a separate event (`independent`); only `supersedes`
becomes an update. The evaluator reports `all required@10`, the share of
questions with every required group in the top 10. The project owner accepted
nine disputed categories in the [approved snapshot](../../eval/longmemeval_knowledge_update_annotations_v3_category_approved_2026-11-25.json).
Required evidence and supersession relations remain provisional.

All three controls passed in the [64-question v3 run](../../experiments/results/longmemeval_v3_category_approved_2026-11-25.md).
Applying the annotated updates improved reciprocal rank by 0.156 for lexical
and 0.140 for MiniLM over 44 current-value questions. All required@10 was
unchanged for those questions. It fell on seven of seven questions that need
superseded evidence with lexical retrieval and six of seven with MiniLM. For the
six questions requiring two pieces, lexical first hit@10 stayed at 1.000 while
all required@10 fell from 1.000 to 0.167.

The [v3 runner](../../experiments/longmemeval_v3.py) uses oracle updates to measure the
effects of archiving. The versions 1 and 2 experiments used different cohorts,
edges, and metrics. The [earlier v3 report](../../experiments/results/longmemeval_v3.md)
records the separate 68-question run.

## LongMemEval: update-detector baselines

The [approved-cohort detector run](../../experiments/results/longmemeval_detector_baselines_category_approved_2026-11-25.md)
evaluated three shipped baselines on 51 annotated update cases and 13
no-update cases. Both controls passed. Candidate search found a true earlier
turn in its top five for 49/51 update cases. **None of the detectors met the
preset usability rule.**

| Detector | Correct targets on 44 current cases | Fires on 13 no-update cases | Fires on 640 control turns |
| --- | ---: | ---: | ---: |
| Overlap | 0 | 0 | 14 |
| N-gram hash | 11 | 5 | 155 |
| MiniLM | 9 | 7 | 236 |

The [detector runner](../../experiments/longmemeval_detector_baselines.py) tests
positive cases at the annotated confirmation turn. The [earlier baseline](../../experiments/results/longmemeval_detector_baselines.md)
used the previous cohort and probed a different turn for two cases.

## LongMemEval: silence

Search always returns its best matches, so a question whose answer was never
stored gets something back anyway. Each result carries the raw signals behind
its rank (see [Retrieval](links_and_retrieval.md#retrieval)), so a caller can stay silent when even
the best match is weak.
[experiments/longmemeval_silence.py](../../experiments/longmemeval_silence.py)
asks how well that works, using the benchmark's 30 abstention questions. Each
asks about a detail the user never gave ("the name of my hamster" when they only
mentioned a cat). For 29 of them the benchmark also holds the answerable
original question, which gives matched pairs. Controls: questions about
something unrelated to the store (silence should be easy) and random words
(no separation expected). The decision rule was fixed before the run; one
control turned out to be flawed and was replaced afterwards, with no threshold
changed (details in the write-up). The full write-up is in
[experiments/results/longmemeval_silence.md](../../experiments/results/longmemeval_silence.md).

- **The signals carry information.** For three signals (BM25 score, coverage of
  the question's rare words, MiniLM similarity), the answerable question scored
  above its near-miss twin in 22 to 25 of 29 pairs.
- **But a gate silences few near-miss questions.** A threshold that keeps 90%
  of answerable questions silenced 10% to 30% of the near-miss ones. It
  silenced 38% to 86% of questions about something unrelated (coverage 72% to
  83%, depending on the calibration set), so coverage or MiniLM work as an
  "unrelated question" filter, not as a check for a missing detail. By the
  pre-set rule none of the signals is a useful gate.
- **Silencing is not free.** The overall hit rate fell from 0.88 to about 0.82.
  The questions it silenced were less likely to be hits than the rest (the
  evidence was in the top 5 for 54% of them against 91%), but over half of them
  still were.
