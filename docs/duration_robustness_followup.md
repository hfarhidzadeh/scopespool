# Duration equivalence robustness follow-up

The original duration prototype could match part of a numeric expression and
accept claims with different meanings. For example, it treated `1,001 hours`
and `1,060 minutes` as equivalent by matching only the digits after the comma.
It also treated `1 hour and a half` as equivalent to `60 minutes and a half`,
although the two halves refer to different units. Similar partial matches were
possible with spaced fractions and spaced or Unicode minus signs.

The separate `experiments/store_equivalence_robust.py` candidate refuses
conversion when either claim contains a comma-separated number, a slash
fraction, a signed number, or an “and a half/quarter” expression. Exact text
matches retain their prior behavior. Six direct regression cases now abstain,
and two of those cases remain disputes when run through `MemoryStore`.
Existing tests also cover changed subject, location, time, negation, ranges,
approximation and multiple durations.

The existing synthetic prototype is preserved byte-for-byte at SHA-256
`0d72bfba8be417097ec9190d8fa0ac2674bbdea72c2cffc842ce34479926cbca`, so
the previously frozen holdout plan still identifies its original method.
The new candidate has SHA-256
`8b84b756cbc83ce42bd795d139bb9b61d0a75ee7ad4bbc4a4e697324e4ec7320`.
It passed the existing 18-case synthetic probe, recorded in
`experiments/results/store_equivalence_robust_2026-12-15.json`. No earlier
holdout was rescored. The candidate uses conservative pattern checks and does
not establish general semantic equivalence across arbitrary wording.

Run the original, historical holdout, and new regression tests with
`python3 -m unittest discover -s tests -p 'test_store_equivalence*.py'`.
