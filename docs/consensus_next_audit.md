# Audit of the round-two AI consensus

The saved candidate was rebuilt from its frozen inputs and matched byte for
byte. Its SHA-256 is `7f5355502dd97d4f7de27fd0916e83c1e08c6b7941383630f122b752564a6efe`.
The pinned cleaned dataset hashes to `d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442`.
The tracked base annotation snapshot and the manifest both identify SHA-256
`a2b75e3795557b9aa15fe84fda8eaba2284458ba947eafc22e353698936ae2b8`.

All 70 annotations have dispositions. Four retained cases match the
previous candidate exactly. Five newly admitted cases have at least three
matching complete agent judgments. The 61 unresolved cases remain excluded,
with empty required evidence and supersession lists. The audit validates the
packet and input hashes and ballot structure using the existing builder, then
checks the saved candidate against a fresh rebuild.

The four original cases use two-agent exact agreement. The five added cases
use the frozen three-of-four rule. AI-agent reviews may share correlated
errors; agreement and valid turn references do not establish that an answer
or relation is semantically correct. The sample comprises nine eligible
questions in nine mapped families, six positive and three negative. It fails
the current detector readiness thresholds. The family mapping combines shared
session IDs and a manually specified related-scenario mapping; it should be
treated as a conservative working grouping, not proof that the nine are
statistically independent.

The machine-readable [audit](../experiments/results/consensus_audit_round2.json)
records the candidate, data, base and ballot hashes and the readiness counts.
The underlying study packets and ballots remain in local ignored data.

To reproduce the audit with those local study files, choose a fresh output path:

```sh
python3 -I experiments/consensus_audit_round2.py \
  --study-data data \
  --candidate data/review_2026-12-13/evidence/round2/ai_consensus_round2.json \
  --output /tmp/consensus_audit_fresh.json
```
