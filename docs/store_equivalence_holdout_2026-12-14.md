# Independent synthetic family probe

A fresh authored probe contains 16 scenario families, one pair per family. Its
[dataset](../experiments/store_equivalence_holdout_cases.json) and
[plan](../experiments/store_equivalence_holdout_plan.json) were written before
scoring and bind the exact SHA-256 of both the dataset and the revised method.
The prior LongMemEval study used all 12 available reviewed families for its
development or held-out stages. No additional independently reviewed benchmark
families were established for this run. The new examples are synthetic and
were written with knowledge of the method's broad scope.

The selective duration rule accepts exact conversions among seconds, minutes,
hours and days when the remaining normalized text agrees. It abstains when it
cannot establish equivalence. The exact baseline treats any different text as
a dispute. The probe passes each pair through a fresh MemoryStore with two
attributed reporters and independently records the raw store dispute and the
selective decision. Each family has a synthetic reference relation. The raw
store treats a false equivalence callback as unequal, including selective
abstentions, so its dispute count and the selective counts differ.

| Measure | Exact baseline | Duration rule |
| --- | ---: | ---: |
| Cases | 16 | 16 |
| Open references | 3 | 3 |
| Method abstentions | 0 | 12 |
| False agreements on determinate references | 0 | 0 |
| False disputes on determinate references | 8 | 0 |
| Viewer-isolation controls passed | 16 | 16 |
| Source-attribution controls passed | 16 | 16 |

The duration rule made four equivalence decisions, all on equivalent synthetic
references. It abstained on one equivalent pair using “half an hour”, four
incompatible pairs, four distinct-compatible pairs, and three open references.
The family outcomes are shown below. “Open” describes the reference; the
duration method abstained on all three of those cases.

| Family | Exact baseline | Duration rule |
| --- | --- | --- |
| orchid_watering | False dispute | Correct equivalence |
| stargazing | False dispute | Correct equivalence |
| bread_rise | False dispute | Correct equivalence |
| bead_work | False dispute | Abstain |
| trail_cleanup | Correct equivalence | Correct equivalence |
| keyboard_lesson | False dispute | Abstain |
| museum_route | False dispute | Abstain |
| garden_helpers | False dispute | Abstain |
| birdwatch_sites | False dispute | Abstain |
| library_closing | Correct dispute | Abstain |
| exam_length | Correct dispute | Abstain |
| single_flight | Correct dispute | Abstain |
| swimming_race | Correct dispute | Abstain |
| bus_uncertain | Open | Abstain |
| painting_break | Open | Abstain |
| garden_approx | Open | Abstain |

The full per-family outcomes are recorded in the
[report](../experiments/results/store_equivalence_holdout_synthetic_2026-12-14.json).
This hand-authored, small probe checks the declared cases and store integration;
it does not estimate accuracy on real text or generalization to benchmark data.
A fresh benchmark study would first need independent source families, reviewed
reference relations, and a family split frozen before evaluation.

To rerun, choose a new output path:

```sh
python3 -I experiments/store_equivalence_holdout_run.py --output /tmp/store-equivalence-fresh.json
python3 -m unittest discover -s tests -p 'test_store_equivalence_holdout.py'
```
