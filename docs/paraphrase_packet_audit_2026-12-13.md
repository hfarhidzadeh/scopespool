# Paraphrase review packet audit

**Hand-out note (2026-12-19):** reviewers receive the re-blinded copies made by `experiments/reblind_review_packets.py`, not the original packets named here (see [re-blinded review packets](packet_reblinding.md)). Map each returned ballot back with `--map-back` before running the adjudication scripts, which take the original manifests and reviewer ZIP.

Audited the local packet prepared on December 13, 2026. No claim-equivalence judgments were made.

## Integrity checks

- The coordinator manifest contains 48 cases across 12 source families, exactly four cases per family.
- All three blank ballot copies contain the same 48 case IDs. Every `relation`, `usable`, `rationale`, and `notes` field is null.
- Reviewer A and reviewer B directories are byte-identical copies of the reviewer packet, as expected before assignment. They are separate files for independent return; do not merge or circulate completed ballots between reviewers.
- The reviewer ZIP contains only `instructions.md`, `claim_pairs.md`, and `ballot.json`; each file matches the generated reviewer directory byte-for-byte.
- ZIP SHA-256 matches the manifest's `reviewer_zip_sha256` (`872e0dc06021ee69fba5abb60058a273dabae085874a0bd954461b2c7a8f361e`). Manifest source data SHA-256 is `d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442`.
- Reviewer-facing claim pairs do not expose source-family names, source question IDs, variant stressors, or author provenance. Those remain in the coordinator manifest.

## Review procedure

Give each reviewer one independent copy of `longmemeval_paraphrase_reviewer_packet.zip`. Ask them to fill every relation as `equivalent`, `incompatible`, `distinct_compatible`, or `open`, and mark unusable excerpts with a reason. Preserve the original blank packet and return each completed ballot separately into the local `reviewer_a/` and `reviewer_b/` directories.

After both ballots arrive, create a new worksheet without overwriting prior outputs:

```sh
python -I experiments/longmemeval_adjudicate_paraphrases.py \
  --manifest data/review_2026-12-13/paraphrase/coordinator/manifest.json \
  --packet data/review_2026-12-13/paraphrase/longmemeval_paraphrase_reviewer_packet.zip \
  --ballot-a data/review_2026-12-13/paraphrase/reviewer_a/ballot.json \
  --ballot-b data/review_2026-12-13/paraphrase/reviewer_b/ballot.json \
  --output data/review_2026-12-13/paraphrase/coordinator/worksheet.json
```

The command checks completeness, distinct reviewer IDs, pair IDs, and the packet hash. Coordinator adjudication remains required. Before scoring, freeze adjudicated labels and assign whole source families to development or holdout; do not split pairs from one family across sets. Report false merges of incompatible/distinct claims and unresolved/open rates. The packet contains 12 families, so any held-out estimate is a small pilot.
