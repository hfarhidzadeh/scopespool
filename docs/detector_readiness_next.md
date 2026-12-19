# Detector readiness audit of the second-round candidate

**Frozen on 2026-12-19 by the project owner.** No further AI-agent ballots or adjudication rounds, and no detector splitting or tuning on AI-agent labels. Labels for detector work will come from the human review of the [re-blinded packets](packet_reblinding.md).

The December 14 exploratory AI-agent candidate contains nine eligible cases,
including six supersession-positive and three negative cases, in nine families.
Sixty-one of the 70 cases remain unresolved or excluded. The candidate does
not pass the recorded thresholds for detector splitting and tuning.

| Requirement | Current | Threshold | Individual shortfall |
| --- | ---: | ---: | ---: |
| Eligible questions | 9 | 60 | 51 |
| Supersession-positive questions | 6 | 20 | 14 |
| Negative questions | 3 | 20 | 17 |
| Families | 9 | 30 | 21 |

At least 51 additional eligible questions would be required to satisfy these
four total-count thresholds at once. This is a lower bound: 14 of them must be
positive, 17 negative, at least 21 must add distinct families, and whole-family
allocation must still leave at least 10 positives and 10 negatives in each
split. Additional labels must pass the study's frozen candidate-selection rule;
numerical eligibility does not establish their correctness.

The audit independently reconstructed the candidate from its frozen inputs and
four AI-agent ballots. It verified the candidate and source hashes against the
recorded readiness report, recomputed the family map from shown source sessions
and the named scenario links, and checked that the case-level dispositions sum
to the recorded 4 retained, 5 newly admitted, and 61 unresolved. A focused
check confirmed that an excluded question can bridge two eligible questions
into the same family. Another check confirms that 30 positives in one family
cannot be split across development and holdout.

Family grouping uses the sessions shown in the reviewer packet plus the
explicit related-scenario list. Other shared facts, scenarios or sessions not
shown in the packet may still require grouping, so nine is the count under this
mapping. Check new source material and scenario links before freezing a larger
split. AI-agent consensus is exploratory and can contain shared systematic
errors. The evidence and paraphrase evaluations have different cohorts and
family groupings.

The saved result is [readiness_audit_round2_2026-12-14.json](../experiments/results/readiness_audit_round2_2026-12-14.json).
To reproduce with local study data, choose a new output file:

```sh
python3 -I experiments/readiness_audit_round2.py --study-data data \
  --output /tmp/scopespool-readiness-audit.json
python3 -m unittest discover -s tests -p test_readiness_audit_round2.py
```
