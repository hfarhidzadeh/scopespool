# LongMemEval runbook after independent review

**Hand-out note (2026-12-19):** reviewers receive the re-blinded copies made by `experiments/reblind_review_packets.py`, not the original packets named here (see [re-blinded review packets](packet_reblinding.md)). Map each returned ballot back with `--map-back` before running the adjudication scripts, which take the original manifests and reviewer ZIP.

This runbook starts only after both independent reviewer ballots exist. Keep the
review packets, coordinator manifests, ballots, source data and generated
worksheets in a restricted local study directory; ballots and manifests contain
identifying links to benchmark examples. The current adjudication scripts
compare and validate ballots, but **do not export final annotations**. A
coordinator must complete the worksheets against the source and create a new,
versioned annotation snapshot before any result can be called human-reviewed.

## 1. Validate evidence ballots in batches

Use a new output file for each batch; the script refuses to overwrite one.

```sh
study=/path/to/restricted/evidence-review
python -I experiments/longmemeval_adjudicate_ballots.py \
  --manifest "$study/coordinator/manifest.json" \
  --ballot-a "$study/reviewer_a/ballot.json" \
  --ballot-b "$study/reviewer_b/ballot.json" \
  --batch older_required_overlap \
  --output "$study/priority_comparison.json"

python -I experiments/longmemeval_adjudicate_ballots.py \
  --manifest "$study/coordinator/manifest.json" \
  --ballot-a "$study/reviewer_a/ballot.json" \
  --ballot-b "$study/reviewer_b/ballot.json" \
  --batch other_flagged \
  --output "$study/flagged_comparison.json"

python -I experiments/longmemeval_adjudicate_ballots.py \
  --manifest "$study/coordinator/manifest.json" \
  --ballot-a "$study/reviewer_a/ballot.json" \
  --ballot-b "$study/reviewer_b/ballot.json" \
  --batch remaining \
  --output "$study/remaining_comparison.json"
```

The manifest's priority groups contain 7 older-required overlap cases, 19
other flagged cases and 44 remaining cases. Review all attention flags and
verify cited turn IDs and chronology against the source transcript. The
worksheet's `manual_adjudication` fields are deliberately blank. A coordinator
must record include/exclude/unresolved disposition, answer, required evidence
groups and directed update relations separately, with rationale and reviewer
ballot hashes. Keep unresolved cases explicit and exclude them from metrics
that require a settled label.

## 2. Freeze the annotation snapshot

There is no automated worksheet-to-annotation exporter. Before continuing,
create a new file from
`eval/longmemeval_knowledge_update_annotations_v3_category_approved_2026-11-25.json`;
do not overwrite historical inputs. Apply only coordinator-adjudicated
decisions. Preserve the existing category fields unless separately authorized
category decisions change them. For each case, map the coordinator's supported
answer and evidence groups into `required_evidence_groups`, map only explicitly
adjudicated replacements to directed `supersedes` edges, and preserve
additions/separate events as non-supersession. Excluded cases must be removed
from the scored cohort by the converter's supported exclusion/category scheme;
unresolved evidence/relations must not be silently inferred from prior AI
annotations. If the current schema cannot represent disposition or uncertainty
without changing converter behavior, first add a versioned schema/converter
change and tests. Never label an AI suggestion or script output as a human
decision.

Save a sidecar record with the input data SHA-256, category-approved annotation
SHA-256, both ballot SHA-256 values, three comparison worksheets, manifest hash,
coordinator identity/date, final annotation hash, explicit included/excluded/
unresolved question IDs, group-family split hash, and rationale for every
changed case. Keep examples sharing turns, facts or scenarios in one split.
Freeze this record and the annotation file before running metrics or tuning.

## 3. Regenerate retrieval and detector results

The cleaned dataset used in the recorded run is
`data/longmemeval/longmemeval_s_cleaned.json`. Use the local licensed copy and
record its hash. Write every output to a new stem under a versioned result
directory; never overwrite the historical reports.

```sh
data=/path/to/longmemeval_s_cleaned.json
labels=/path/to/restricted/annotations_v4_human_adjudicated.json
out=experiments/results/longmemeval_v4_human_2026-12-13

python -I experiments/longmemeval_v3.py --data "$data" \
  --annotations "$labels" --semantic ngram --output "$out-lexical-ngram"
python -I experiments/longmemeval_v3.py --data "$data" \
  --annotations "$labels" --semantic sentence-transformers \
  --output "$out-minilm"
python -I experiments/longmemeval_detector_baselines.py --data "$data" \
  --annotations "$labels" --semantic ngram --output "$out-detectors-ngram"
python -I experiments/longmemeval_detector_baselines.py --data "$data" \
  --annotations "$labels" --semantic sentence-transformers \
  --output "$out-detectors-minilm"
```

The report JSON records both data and annotation SHA-256. Verify these against
the frozen manifest, verify cohort sizes and exclusions, and confirm the
reports identify the new annotation snapshot. Use the frozen development/held
out split for any detector thresholds; do not tune on held-out cases. Report
false fires, wrong targets, lost required older evidence, and coverage, with
the annotation, data and split hashes.

## 4. Validate and adjudicate paraphrase ballots

Run only after two independent ballots are complete. `--packet` must point to
the original reviewer ZIP whose hash is in the coordinator manifest. Use
distinct, complete ballot files and a new worksheet path.

```sh
study=/path/to/restricted/paraphrase-review
python -I experiments/longmemeval_adjudicate_paraphrases.py \
  --manifest "$study/coordinator/manifest.json" \
  --packet "$study/longmemeval_paraphrase_reviewer_packet.zip" \
  --ballot-a "$study/reviewer_a/ballot.json" \
  --ballot-b "$study/reviewer_b/ballot.json" \
  --output "$study/comparison.json"
```

The command compares judgments and leaves `manual_adjudication` and family
splits blank. The coordinator must review disagreement and open cases against
the source, record unusable pairs, adjudicated relation and rationale, and
assign all variants of a source family together to development or holdout.
Freeze reviewer, packet, source, worksheet and split hashes before scoring.
There is not yet a production reworded-dispute runner in this checkout; after
labels are frozen, implement and test that experiment before reporting false
agreements, false disputes or unresolved rates. Do not score the pilot using
unadjudicated AI-generated equivalence labels.

## 5. Completion gate

Only call results human-reviewed after the two ballots, coordinator decisions,
source checks, exclusions, relation/evidence annotations, and split are frozen
with hashes. Preserve the provisional historical results and report any cohort
change and uncertainty. Keep reviewer packets and ballots outside public Git;
publish only aggregate results and the appropriately de-identified
adjudication artifacts.
