# Readiness gate for exploratory agent consensus

**Frozen on 2026-12-19 by the project owner.** No further AI-agent ballots or adjudication rounds, and no detector splitting or tuning on AI-agent labels. Labels for detector work will come from the human review of the [re-blinded packets](packet_reblinding.md).

The exact-agreement candidate has four determinate questions: one current,
one both, one latest-event, and one context. It has one supersession-positive
case and three negatives. These observations can support only descriptive
retrieval reporting; they cannot support a detector split, threshold tuning,
or a held-out claim.

Before any future detector work, this gate requires at least 60 eligible
questions, 20 positives, 20 negatives, and 30 independent source families.
Each family-grouped development and holdout split must then contain at least
10 positives and 10 negatives. The split function validates complete family
coverage and refuses to split when any condition fails. Thresholds are fixed
in code before any new run.

The reproducibility wrapper records the candidate and input hashes and can
rerun both existing v3 configurations into a new output directory:

```sh
python3 -I experiments/longmemeval_agent_consensus_eval.py \
  --candidate data/review_2026-12-13/evidence/ai_consensus_candidate.json \
  --data data/longmemeval_s_cleaned.json \
  --run-retrieval \
  --retrieval-output-dir experiments/results/agent_consensus_repro_2026-12-14 \
  --output experiments/results/longmemeval_agent_consensus_readiness_2026-12-14.json
```

The script calls `experiments/longmemeval_v3.py` for n-gram and MiniLM and
stores both commands, report hashes, controls, and decisions in the readiness
JSON. Existing historical and first exploratory reports are not overwritten.
The current candidate fails total and class-balance thresholds, so no family
split is emitted. The current metrics remain exploratory AI-agent results,
not human-adjudicated ground truth.

## December 14 reproduction

The wrapper reran n-gram and cached MiniLM from the same candidate and pinned
input. Both reports contain four questions and all C1-C3 controls passed.
Applying the single supersession edge changed the one old-required question's
all-required score by -1.0 in both backends (p=1.0); the current-value reading
had n=1 and no change. MiniLM minus lexical on all four cases was +0.25
(95% interval 0.00 to 0.75, p=1.0). These are descriptive values from a tiny
agent-derived cohort and have no detector or generalization interpretation.

The machine-readable wrapper report is
`experiments/results/longmemeval_agent_consensus_readiness_2026-12-14.json`;
the reproduced retrieval files are under
`experiments/results/agent_consensus_repro_rerun_2026-12-14/`. Both reports
record the same candidate hash and pinned data hash. The run used the cached
MiniLM through the `RAG/.venv` Python environment in offline mode.

Focused tests:

```sh
python3 -m unittest discover -s tests -p 'test_longmemeval_agent_consensus_eval.py'
```
