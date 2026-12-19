# Exploratory LongMemEval agent consensus

**Frozen on 2026-12-19 by the project owner.** No further AI-agent ballots or adjudication rounds, and no detector splitting or tuning on AI-agent labels. Labels for detector work will come from the human review of the [re-blinded packets](packet_reblinding.md).

Generated December 13, 2026 from two independent AI-agent ballots and the pinned LongMemEval S source. This is an exploratory candidate, not human adjudication, validated ground truth, or a replacement for the historical annotation snapshot.

## Validation and counts

The evidence packet contains 70 cases in batches of 7 older-required overlap, 19 other flagged, and 44 remaining. The ballot validator checks exact case coverage, allowed decision values, nonblank rationale where required, group and edge references against the blinded case's shown user turns, and distinct reviewer identifiers. Source data and base-annotation hashes match the coordinator manifest. The exporter writes a new file with exclusive-create semantics and leaves the original annotation bytes unchanged.

The comparison tool flagged 66 of 70 cases for attention:

| Priority batch | Cases | Flagged | Exact determinate consensus candidate |
| --- | ---: | ---: | ---: |
| Older-required overlap | 7 | 6 | 1 |
| Other flagged | 19 | 18 | 1 |
| Remaining | 44 | 42 | 2 |
| **Total** | **70** | **66** | **4** |

The comparison reports per-field answer, evidence-group, evidence-status and relation differences in `data/review_2026-12-13/evidence/ai_agent_comparison.json`. The candidate is `data/review_2026-12-13/evidence/ai_consensus_candidate.json`. Its SHA-256 is `f4dbaf88f6dec2b75d99490b61d2fe72c3adb689f19ac4ebc45d919256b5640b`. The original category-approved snapshot hash remains `a2b75e3795557b9aa15fe84fda8eaba2284458ba947eafc22e353698936ae2b8`.

Only cases with exact agreement on determinate supported evidence and relation decisions are included. All other cases are explicitly excluded from scored cohorts in this candidate and listed as unresolved. This conservative export does not resolve disagreements by choosing either agent's answer.

## Limits and next validation

The ballot schema verifies that relation endpoints are distinct, allowed source turns and relations are valid. It does not establish that the relation is factually correct or chronologically warranted. Coordinator/source checks remain necessary for any claim beyond this AI-agent pilot. Do not compare these candidate metrics with historical v3 results as if the labels were unchanged.

The supported post-review steps are to validate the new candidate, report its small cohort, run retrieval and detector analyses under this explicit exploratory label, and keep unresolved cases visible. The results must retain the candidate, ballot, manifest, source and script hashes.
