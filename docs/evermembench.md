# EverMemBench-Dynamic retrieval

ScopeSpool loads the five published projects independently. Each message keeps its
speaker, group, timestamp, date and original message index. Its key within the
project is `date|group|index`. Within each day and group, `related_to` links
join consecutive messages in index order. Each question keeps its original
wording and identifies how many groups contributed evidence. [Dataset and evidence schema](https://huggingface.co/datasets/EverMind-AI/EverMemBench-Dynamic) · [Hu et al., EverMemBench v3](https://arxiv.org/html/2602.01313v3)

One `R` entry names a date, group and one or more message indices or inclusive
ranges. Retrieving any referenced message covers that entry. All-required@10
counts questions for which the first ten returned messages cover every entry.
The authors supply contextual passages, so this metric measures retrieval of
cited evidence. Answer correctness requires a separate evaluation.

## Use the release

Keep the data outside the repository. With the pinned dataset checkout at
`/path/to/EverMemBench-Dynamic`, the loader reads `01/dialogue.json` and
`01/qa_01.json` through their `05/` counterparts. It verifies all input bytes
against SHA-256 digests and raises an error for an unresolved reference.
The data card lists Apache-2.0. [Pinned release](https://huggingface.co/datasets/EverMind-AI/EverMemBench-Dynamic/tree/a6b210a32248e841967b7b64a64281d2ff3f669d)

To download those ten files with the Hugging Face CLI, use the revision and
file filter below. [Download command](https://huggingface.co/docs/huggingface_hub/guides/cli#download-a-dataset-a-space-or-a-kernel)

```bash
hf download EverMind-AI/EverMemBench-Dynamic --repo-type dataset \
  --revision a6b210a32248e841967b7b64a64281d2ff3f669d \
  --include '0[1-5]/*.json' --local-dir /path/to/EverMemBench-Dynamic
```

```python
from pathlib import Path
from dynmemory.evermembench import load_topic

project = load_topic(Path("/path/to/EverMemBench-Dynamic"), "01")
question = project["queries"][0]
evidence_groups = question["required_groups"]
```

## Verify the loader

Run from the repository root. The experiment writes aggregate counts, input
digests and code digests. It keeps the source files intact.

```bash
results_dir="$(mktemp -d)"
python3 -I experiments/evermembench_control.py \
  --data /path/to/EverMemBench-Dynamic \
  --workers 2 --output "$results_dir/evermembench_control.json"
python3 -I experiments/evermembench_control.py \
  --data /path/to/EverMemBench-Dynamic --topic 01 --fault off-by-one \
  --output "$results_dir/evermembench_control_fault.json"
```

For each question with at most ten evidence entries, an independent reader
selects the highest matching message index in each raw `R` entry and appends
one unique token to each selected message. The runner restores those rows after
the search, so each question sees the original topic with just its own
witnesses marked. It loads every message of a project into an in-memory
ScopeSpool store and calls the public lexical search with a limit of ten,
without links or an embedder, and checks the converted groups against the raw
intervals. An unplanted token must return zero results. The report counts
questions above the cutoff separately.

**Run 1 failed, and the rule was changed.** The criterion first fixed was
lexical all-required@10 of 1.0 when the token is appended to the original
question. Run 1 reached 117 of 2,212 eligible questions (0.053); Codex and an
independent audit produced byte-identical reports
([run 1](../experiments/results/evermembench_control_run1_superseded/evermembench_control.json)).
The loader was not at fault: in every topic the token alone returned exactly
the planted messages and covered every entry. The rule was unachievable with
BM25, because one rare token cannot outrank messages that match several of the
question's mid-frequency words, and length normalisation penalises the long
planted messages. A test reproduces this on a small fixture.

On 2026-11-26, before run 2, the rule became: **the token-only query's lexical
top 10 covers every entry of every eligible question, and an unplanted token
returns zero results**. This checks that each planted witness is stored,
retrievable through the public search and maps back to a coordinate inside its
entry. It no longer measures whether the question text ranks the evidence; run
1's 0.053 is that measure. `--rule original` reproduces run 1. The docstring of
`experiments/evermembench_control.py` keeps the original rule and records the
change.

[Run 2](../experiments/results/evermembench_control_run2_superseded/evermembench_control.md)
passed: 2,212 of 2,212 eligible questions across the five projects (444, 433,
439, 434 and 462), with no hits for the unplanted token; 188 questions with
more than ten entries were counted separately. Its fault check plants each
witness one message index higher (a 0-/1-based mix-up), which is never inside
its entry; on project 01 it failed every question (0 of 444), so the rule can
fail. Run 2 used the store from before the lean-scan change.

[Run 3](../experiments/results/evermembench_control.md) repeats run 2 on the
committed store (revision 9a2b964, store SHA-256 `f88e788c…`, recorded in the
report) with the same pinned inputs. Its totals and every per-topic result are
identical to run 2: 2,212 of 2,212, no unplanted-token hits. The
[fault check](../experiments/results/evermembench_control_fault.md) again
failed every project 01 question (0 of 444).

## Retrieval experiment

The [approved retrieval run](../experiments/results/evermembench_retrieval.md)
completed all five projects with the rule dated 2026-11-26. It compared lexical
and n-gram hybrid search, each with and without links, on all-required@10,
group coverage@10 and first-hit reciprocal rank. Of 2,400 questions, 2,212
were eligible for all-required@10; the 188 with more than ten evidence entries
are reported separately. The canary, oracle and shuffled-topic controls all
passed. The report records the pinned input hashes, source hashes and Python
3.9.6 runtime.

The paired all-required@10 change for the n-gram hybrid versus lexical search
was -0.019 (95% bootstrap interval [-0.026, -0.013]); the preset rule classified
this as harm. Links changed the measure by +0.001 (interval [-0.002, +0.004]),
which did not meet the rule for a clear effect. The report includes cohort,
question-type and group-span tables. These are evidence retrieval results;
they do not measure answer correctness, and the n-gram embedder only matches
spelling.

Where the -0.019 change sits, all-required@10, lexical to n-gram hybrid
(differences are the report's table values subtracted; the report gives no
intervals or p-values for type or span, only for cohort):

| Group | Questions | Lexical | Hybrid | Change |
| --- | ---: | ---: | ---: | --- |
| Evidence entries 2-3 | 167 | 0.287 | 0.156 | -0.132 [-0.186, -0.078], p 0.00002 |
| Evidence entries 4-10 | 2,034 | 0.016 | 0.007 | -0.009 [-0.014, -0.004], p 0.0005 |
| Evidence entries 1 | 11 | 1.000 | 0.818 | -0.182 [-0.455, 0.000], p 0.5 |
| Type F_SH | 213 | 0.180 | 0.118 | -0.062 |
| Type F_TP | 300 | 0.132 | 0.074 | -0.058 |
| Type P_Style | 176 | 0.074 | 0.023 | -0.051 |
| Span single_group | 1,609 | 0.057 | 0.032 | -0.025 |
| Span cross_group | 791 | 0.002 | 0.000 | -0.002 |

The other six types (F_MH, MA_C, MA_P, MA_U, P_Skill, P_Title) have lexical
all-required@10 of 0.015 or less, so their changes are at most 0.015 in size.
Coverage@10 is lower under the hybrid in every type, and reciprocal rank in
all types except MA_C (0.179 to 0.180). The cohort intervals are the report's
paired bootstrap intervals; the type and span rows are descriptive.

The main run's shuffled-topic control used lexical search. The separate
[n-gram shuffled control](../experiments/results/evermembench_ngram_negative.json)
also passed: all-required@10 was 0.0000 and group coverage@10 was 0.00827 over
2,212 eligible questions, below the fixed 0.02 and 0.10 limits respectively.

Comparisons use paired bootstrap intervals and sign-flip tests with a Holm
adjustment. The runner requires `--approved` for recorded runs; `--smoke`
writes only outside `experiments/results/`. It saves each completed topic
under `data/evermembench_retrieval_checkpoints/` by default and rejects cached
results whose input or source hashes do not match the current run. A topic's
work is saved only after that topic finishes; an interruption can still lose
its unfinished work. Full runs can take several hours on a loaded machine.

A follow-up with a semantic embedder (all-MiniLM-L6-v2) is specified in
[the MiniLM pre-registration](evermembench_minilm_retrieval_preregistration.md).
The project owner approved it on 2026-12-18, as drafted, with
sentence-transformers 3.4.1 (pre-registration SHA-256 `40e597ad…`, recorded
in full with the run).

### MiniLM retrieval run (2026-12-18)

The [approved MiniLM run](../experiments/results/evermembench_retrieval_minilm.md)
completed all five topics on 2026-12-18. Under the pre-registered rule, the
outcomes on all-required@10 over the 2,212 eligible questions were:

| Reading | Mean change | 95% interval | p | Holm p | Class under the rule |
| --- | ---: | --- | ---: | ---: | --- |
| A: MiniLM hybrid minus lexical | +0.005 | [-0.002, +0.011] | 0.247 | 0.493 | no clear effect |
| C: MiniLM hybrid with links minus MiniLM hybrid | -0.001 | [-0.004, +0.001] | 0.453 | 0.493 | no clear effect |
| D: MiniLM hybrid minus n-gram hybrid | +0.024 | [+0.016, +0.031] | <0.0001 | <0.001 | helps |

All four controls passed:

- C0: the canary.
- C1: the oracle, on 2,212 eligible questions.
- C2: shuffled topic with lexical search. All-required@10 was 0.000 and
  coverage@10 0.007.
- C3: shuffled topic through the MiniLM hybrid. All-required@10 was 0.000 and
  coverage@10 0.008. The limits for C2 and C3 are 0.02 and 0.10.

The report also gives the cohort, question-type and span tables. As with the
first run, these are evidence-retrieval measures, not answer correctness.

Checks made after the run:

- The Holm values and the three mean changes were recomputed from the
  per-question rows.
- The lexical configuration matches the
  [first approved run](../experiments/results/evermembench_retrieval.md)
  question for question.
- The `ngram` configuration matches that run's n-gram hybrid on all three
  measures, and again gives -0.019 against lexical. The dataset revision and
  input hashes are the same as in that run.

The report records:

- The model: weights `f8770195…`, tokenizer `6b26f2fe…` and config
  `a9499d7c…`, the hashes of the MiniLM audience run.
- sentence-transformers 3.4.1, transformers 4.46.3, torch 2.2.2 and NumPy
  1.26.4 on Python 3.11.0, CPU, with maximum sequence length 256.
- The source hashes of the code at commit `cf281c1`.

The run took 20,209 s. The machine was shared with other heavy work for most
of the run, so this is not a timing measurement.

The pre-registration's "Command after approval" section still names
sentence-transformers 2.7.0 "or the version the owner prefers". The owner
pinned 3.4.1, as recorded in its "Owner decisions" section.

## Audience test

`experiments/evermembench_audience.py` asks whether group boundaries hold on
real multi-group histories. Each project's groups become channels; each
speaker joins every group they posted in, and each message is written as its
speaker. For every cross-group question, a fixed seed picks an asker who posted
in some but not all of the cited groups. Three searches are compared: FULL (the
whole project store, searched as the asker), VISIBLE (a store holding only the
asker's groups, searched as the asker) and POWER (the full store, searched by a
synthetic member of every group). Its rules were fixed in the script's
docstring on 2026-11-26:

1. Determinism: project 01 processed twice gives identical results.
2. Power: POWER ranks cited evidence from a group hidden from the asker in its
   top 10 in at least 25% of questions; otherwise rules 3 and 4 could pass
   without testing anything.
3. Noninterference: FULL and VISIBLE return the same keys in the same order,
   with scores within 1e-9, so hidden groups cannot shift scores either.
4. No message from a hidden group appears in FULL's top 10.

A leak fault (FULL searched without viewers) must fail rules 3 and 4 each in at
least 25% of questions.

The [recorded run](../experiments/results/evermembench_audience.md) covered all
791 cross-group questions in projects 01–05 (none skipped, 125 distinct
askers) on the store with SHA-256 `40258276…`. Verdict: no leak across
groups. Rule 1 held; rule 2 held in 354 of 791 questions (44.8%); rules 3 and 4
held in all 791. All-required@10 over the cited groups the asker can see was
0.059. The [fault run](../experiments/results/evermembench_audience_fault.md)
failed rule 3 in 791 of 791 questions and rule 4 in 729 of 791, so the test
detects the leak it is for.

**Hybrid search.** `--embedder ngram` runs the same workload with every store
built with `NGramHashEmbedder` (character 3-grams, 512 dimensions,
`min_similarity` 0.25), so search fuses the lexical and vector rankings. Its
rules were written in the script's docstring on 2026-11-27, before any n-gram
run: the same four rules, the same 1e-9 score tolerance and the same fault
criterion. Hidden memories are dropped before both rankings, a cosine score
depends only on the memory's own vector, and the fusion and normalisation use
visible memories only, so any score difference would be a leak. A unit test
plants a fault that only takes the top cosine matches over the whole store
before dropping hidden ones; rule 3 catches it through the scores alone. The
[n-gram run](../experiments/results/evermembench_audience_ngram.md) covered the
same 791 questions on the store with SHA-256 `40258276…`. Verdict: no leak
across groups. Rule 1 held; rule 2 held in 307 of 791 questions (38.8%); rules
3 and 4 held in all 791. All-required@10 was 0.038. The
[n-gram fault run](../experiments/results/evermembench_audience_ngram_fault.md)
failed rule 3 in 791 of 791 and rule 4 in 749 of 791. The store has changed
since only in how prune reads its candidates, which search does not use. The
n-gram embedder matches spelling, not meaning, so this tests the vector path's
isolation, not a semantic model's.

**MiniLM.** The [full run](../experiments/results/evermembench_audience_minilm.md)
completed on December 6 with all 791 cross-group questions across the five
projects and no skipped questions. Determinism held; the power control ranked
hidden cited evidence for 359/791 questions (45.4%), above the fixed 25% floor.
FULL equalled VISIBLE for 791/791 questions, and no hidden-group message appeared
in FULL's top ten for any question. Visible-group all-required@10 was 0.05689.
The [leak-fault run](../experiments/results/evermembench_audience_minilm_fault.md)
failed noninterference for 791/791 questions and hidden exclusion for 693/791
(87.6%), exceeding both fixed detection thresholds. The two runs used identical
question IDs, staged askers, input fingerprints and model provenance. These
results support the audience-isolation rule on this staged cohort; they do not
establish answer accuracy or universal isolation on other data.

These are preserved results from runner commit `9ed2ee1` (script SHA-256
`bc38a3114597…`), before the later query-prefix checkpoints and n-gram caching.
The measured store SHA-256 is `dd592ed785db…`. Both runs used Python 3.11.0,
sentence-transformers 3.4.1, transformers 4.46.3, torch 2.2.2 and NumPy 1.26.4,
with cached `all-MiniLM-L6-v2` on CPU, maximum sequence length 256 and minimum
similarity 0.3. The JSON reports record full source, input, weight, tokenizer
and configuration hashes; the model weight fingerprint is `f8770195e709…`.
The saved reports were checked against the original source, pinned inputs and
topic/determinism checkpoints before publication, and the cached model's
fingerprints were rechecked. They are not reruns of the newer runner.

Audience runs save completed topics and the determinism check in a checkpoint
directory. Use `--checkpoint-dir` to choose a durable location and reuse it
when resuming the same command. Checkpoints validate the dataset, source,
runtime, model and run options before reuse; a mismatched checkpoint is refused.
Normal and leak-fault runs need separate checkpoint directories. Progress
messages identify store construction, visible-group comparisons and completed
topics. An interrupted topic must be recomputed.

Limits: the asker is staged, since the dataset names none; membership is
inferred from who posted, so members who never posted are missing; membership
is not dated, so a member reads a group's whole history; there is no roster;
group names only mean something within one project; the default run is
lexical, and the recorded hybrid runs use n-gram or MiniLM as named above.

```bash
python3 -I experiments/evermembench_audience.py --data /path/to/EverMemBench-Dynamic \
  --output "$results_dir/evermembench_audience"
python3 -I experiments/evermembench_audience.py --data /path/to/EverMemBench-Dynamic \
  --fault leak --output "$results_dir/evermembench_audience_fault"
python3 -I experiments/evermembench_audience.py --data /path/to/EverMemBench-Dynamic \
  --embedder ngram --output "$results_dir/evermembench_audience_ngram"
python3 -I experiments/evermembench_audience.py --data /path/to/EverMemBench-Dynamic \
  --embedder ngram --fault leak --output "$results_dir/evermembench_audience_ngram_fault"
```

Each lexical run took about 25 minutes on Python 3.9; the n-gram runs took 44
minutes (normal) and 61 minutes (fault) on a shared, loaded machine.
