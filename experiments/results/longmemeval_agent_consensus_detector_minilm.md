# Update-detector baselines on LongMemEval (version 3, reviewed annotations; provisional)

Real LongMemEval text; no LLM. 4 questions (1 positives with a `supersedes` edge, 3 negatives); MiniLM backend: sentence-transformers.
Annotations: `ai_consensus_candidate.json` (sha256 f4dbaf88f6dec2b7); data sha256 d6f21ea9d60a0d56.
Annotations are provisional; see the selected file's review metadata for category decisions. Required-evidence groups and update relations remain partly AI-derived.
See the docstring of `experiments/longmemeval_detector_baselines.py` for the design and rule.

## Controls

- C1 (`never` equals no updates and fires 0 times): True
- C2 (`oracle-cand` is right exactly where a true target is a candidate, and matches the oracle there): True

**Verdict: overlap: not usable (a, b, e); hash: not usable (a, b, c, d, e); minilm: not usable (a, b, c, d, e)**

Candidate recall (a true old turn among the 5 candidates): 1 of 1 old turns; 1 of 1 positive questions.

## Detectors at their shipped defaults

| Detector | Positives: fired / correct / wrong | Current recall | Negatives fired | Control turns fired | Recovery of oracle RR gain | Conditions failed |
| --- | --- | --- | --- | --- | --- | --- |
| overlap | 0 / 0 / 0 of 1 | nan (0 of 0) | 0 of 3 | 0 of 40 | - | a; b; e |
| hash | 1 / 0 / 1 of 1 | nan (0 of 0) | 1 of 3 | 9 of 40 | - | a; b; c; d; e |
| minilm | 1 / 0 / 1 of 1 | nan (0 of 0) | 1 of 3 | 14 of 40 | - | a; b; c; d; e |
| top | 1 / 0 / 1 of 1 | nan (0 of 0) | 3 of 3 | 40 of 40 | - | - |
| never | 0 / 0 / 0 of 1 | nan (0 of 0) | 0 of 3 | 0 of 40 | - | - |
| oracle-cand | 1 / 1 / 0 of 1 | nan (0 of 0) | 0 of 3 | 0 of 40 | - | - |

Condition letters: a recall, b beats random, c control-turn fire rate, d negative fire rate, e recovery.

## Recall against random (current positives, correct minus expected-by-chance)

- overlap: -
- hash: -
- minilm: -
- top: -

## End to end, current cohort (reciprocal rank of the first required turn, depth 10)

- Oracle gain over no updates: -
- overlap gain over no updates: -
- hash gain over no updates: -
- minilm gain over no updates: -
- top gain over no updates: -

## Retrieval by cohort (mean over questions)

| Arm | Cohort | n | RR | all required@10 |
| --- | --- | --- | --- | --- |
| none | current | 1 | 0.000 | 0.000 |
| none | both | 1 | 0.500 | 1.000 |
| none | latest_event | 1 | 1.000 | 1.000 |
| none | context | 1 | 0.500 | 1.000 |
| none | all | 4 | 0.500 | 0.750 |
| oracle | current | 1 | 0.000 | 0.000 |
| oracle | both | 1 | 0.500 | 0.000 |
| oracle | latest_event | 1 | 1.000 | 1.000 |
| oracle | context | 1 | 0.500 | 1.000 |
| oracle | all | 4 | 0.500 | 0.500 |
| overlap | current | 1 | 0.000 | 0.000 |
| overlap | both | 1 | 0.500 | 1.000 |
| overlap | latest_event | 1 | 1.000 | 1.000 |
| overlap | context | 1 | 0.500 | 1.000 |
| overlap | all | 4 | 0.500 | 0.750 |
| hash | current | 1 | 0.000 | 0.000 |
| hash | both | 1 | 1.000 | 1.000 |
| hash | latest_event | 1 | 1.000 | 1.000 |
| hash | context | 1 | 1.000 | 1.000 |
| hash | all | 4 | 0.750 | 0.750 |
| minilm | current | 1 | 0.000 | 0.000 |
| minilm | both | 1 | 1.000 | 1.000 |
| minilm | latest_event | 1 | 1.000 | 1.000 |
| minilm | context | 1 | 0.500 | 1.000 |
| minilm | all | 4 | 0.625 | 0.750 |
| top | current | 1 | 0.000 | 0.000 |
| top | both | 1 | 1.000 | 1.000 |
| top | latest_event | 1 | 1.000 | 1.000 |
| top | context | 1 | 0.500 | 1.000 |
| top | all | 4 | 0.625 | 0.750 |
| random | current | 1 | 0.071 | 0.500 |
| random | both | 1 | 0.550 | 0.700 |
| random | latest_event | 1 | 1.000 | 1.000 |
| random | context | 1 | 0.700 | 1.000 |
| random | all | 4 | 0.580 | 0.800 |

## Threshold sweep (reported, not part of the verdict)

| Detector | Threshold | Current recall | Wrong target (positives) | Negatives fired | Control turns fired |
| --- | --- | --- | --- | --- | --- |
| overlap | 0.2 | nan | 1 | 1 | 12 of 40 |
| overlap | 0.3 | nan | 1 | 0 | 6 of 40 |
| overlap | 0.4 | nan | 0 | 0 | 1 of 40 |
| overlap | 0.5 | nan | 0 | 0 | 0 of 40 |
| overlap | 0.6 | nan | 0 | 0 | 0 of 40 |
| hash | 0.4 | nan | 1 | 3 | 35 of 40 |
| hash | 0.5 | nan | 1 | 3 | 22 of 40 |
| hash | 0.6 | nan | 1 | 1 | 9 of 40 |
| hash | 0.7 | nan | 1 | 0 | 3 of 40 |
| hash | 0.8 | nan | 0 | 0 | 0 of 40 |
| minilm | 0.4 | nan | 1 | 2 | 29 of 40 |
| minilm | 0.5 | nan | 1 | 1 | 22 of 40 |
| minilm | 0.6 | nan | 1 | 1 | 14 of 40 |
| minilm | 0.7 | nan | 0 | 0 | 7 of 40 |
| minilm | 0.8 | nan | 0 | 0 | 1 of 40 |

Limits: the annotations are provisional; candidates come from BM25 over the whole store filtered to earlier turns; only the decision for the new turn is applied, so control-turn fires are counted but their harm is not measured; a control-turn fire may be a genuine unlabelled update, so that rate is an upper bound; baselines are simple by design and a model-based detector is not tested here.
