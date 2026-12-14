# Reproduce the exploratory agent-consensus analyses

These commands reproduce an AI-agent pilot. They do not create human
adjudication or validated labels. Keep the original annotation snapshot and
historical reports intact. Paths below refer to the local study data copied
from the pinned December 13 review packet.

## Rebuild and validate the conservative evidence candidate

```sh
python3 -I experiments/longmemeval_export_consensus.py \
  --manifest data/review_2026-12-13/evidence/coordinator/manifest.json \
  --ballot-a data/review_2026-12-13/evidence/reviewer_a/ballot.json \
  --ballot-b data/review_2026-12-13/evidence/reviewer_b/ballot.json \
  --annotations eval/longmemeval_knowledge_update_annotations_v3_category_approved_2026-11-25.json \
  --data data/longmemeval_s_cleaned.json \
  --output data/review_2026-12-13/evidence/ai_consensus_candidate_rebuilt.json
```

The exporter refuses to overwrite an output, verifies source and annotation
hashes, and includes only exact agreement on determinate evidence and relation
decisions. The recorded candidate SHA-256 is
`f4dbaf88f6dec2b75d99490b61d2fe72c3adb689f19ac4ebc45d919256b5640b`.
Only four of 70 cases qualify; 66 remain unresolved or excluded. The candidate
is not suitable for detector tuning or a held-out evaluation.

## Run the small exploratory retrievals

The recorded n-gram and MiniLM reports are in
`experiments/results/longmemeval_agent_consensus_v3_{ngram,minilm}.json` and
`.md`. The four-case cohort contains one current, one both, one latest-event,
and one context case. Read the readiness report before interpreting either
metric:

```sh
cat experiments/results/longmemeval_agent_consensus_readiness.md
```

The detector has only one positive and three negatives. Do not create a split,
tune thresholds, or claim held-out performance from this sample.

## Run the paraphrase pair diagnostic

```sh
python3 -I experiments/longmemeval_agent_reworded_disputes.py \
  --output experiments/results/longmemeval_agent_reworded_disputes_ai_pilot.json
```

The diagnostic reports exact-text behavior against the 44 agreeing agent
labels, reports open references and method abstentions separately, and includes sensitivity excluding
all flagged pairs. Equivalence labels are the comparison reference, so this
is an oracle-style pair diagnostic, not an independent model evaluation or a
full MemoryStore dispute experiment.

The held-out MemoryStore experiment and its fresh-output reproduction commands
are documented in [the paraphrase sensitivity report](paraphrase_sensitivity_2026-12-14.md).

Focused tests:

```sh
python3 -m unittest discover -s tests -p 'test_longmemeval_export_consensus.py'
python3 -m unittest discover -s tests -p 'test_longmemeval_agent_reworded_disputes.py'
```
