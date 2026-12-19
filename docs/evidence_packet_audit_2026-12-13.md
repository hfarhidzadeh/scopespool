# LongMemEval evidence packet audit

**Hand-out note (2026-12-19):** reviewers receive the re-blinded copies made by `experiments/reblind_review_packets.py`, not the original packets named here (see [re-blinded review packets](packet_reblinding.md)). Map each returned ballot back with `--map-back` before running the adjudication scripts, which take the original manifests and reviewer ZIP.

Audit date: 2026-12-13. This checks packet integrity and blinding; it does not
adjudicate evidence or update relations.

## Validation

- The packet contains 70 cases: 7 `older_required_overlap`, 19 `other_flagged`,
  and 44 `remaining`.
- The manifest's source hash matches the cleaned LongMemEval input
  (`d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442`), and
  its annotation hash matches the category approved v3 snapshot
  (`a2b75e3795557b9aa15fe84fda8eaba2284458ba947eafc22e353698936ae2b8`).
- Rebuilding with seed `20261125` reproduced the canonical reviewer files and
  coordinator manifest byte-for-byte. Reviewer A and B packet contents are
  byte-identical, as expected; both ballots have all 70 cases blank.
- The reviewer materials contain questions and chronological source sessions.
  Benchmark reference answers, category labels, proposed evidence groups,
  relation labels, and source-question mapping remain in the coordinator
  manifest, not in either reviewer copy.
- The first batch is the seven cases selected by the generator's
  `required evidence intersects superseded old turn` rule. Case IDs map in the
  coordinator manifest to question IDs `6071bd76`, `e66b632c`, `c6853660`,
  `c4ea545c`, `9bbe84a2`, `031748ae`, and `f685340e` (case order is shuffled;
  use the manifest, not this list, for mapping).

The two reviewer copies are under
`data/review_2026-12-13/evidence/reviewer_a/` and `reviewer_b/`. Keep
`coordinator/manifest.json` private until both ballots are submitted. Reviewers
should not compare answers or see each other's files before submitting. Each
reviewer should fill only their own `ballot.json`, set a distinct reviewer
identifier, and return the completed file unchanged in structure. Preserve an
untouched copy of every blank packet and the original submitted ballots.

When context is missing, the coordinator should give both reviewers the same
additional dated source session and turn IDs, record that supplement, and not
reveal the answer or annotation. After both independent submissions, validate
and compare the priority batch with `experiments/longmemeval_adjudicate_ballots.py`;
then verify each selected turn and resolve evidence and relation decisions
separately against the source. Structural agreement is not itself proof that a
label is correct.

The reproducibility check ignored only the extra `reviewer_a/` and
`reviewer_b/` directories, which are copies made after canonical generation.
No ballot values or labels were changed by this audit.
