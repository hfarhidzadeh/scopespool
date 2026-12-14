# Duration equivalence prototype

This synthetic probe follows the earlier held-out experiment. The earlier holdout
remains reserved and is not an input to this prototype. The fixed rule accepts
only identical case-folded, whitespace-normalized sentences after replacing one
unqualified integer or decimal duration in seconds, minutes, hours or days with its
exact value in seconds. Number words zero through twelve are recognized. Every
other text token must match exactly. The method abstains on unequal sentences,
missing or multiple durations, ranges, or unsupported units. An exact sentence
match is accepted. This conservative rule uses no tuned parameters or ballot
labels. It does not infer whether differing purchases are the same event.

The script exercises synthetic examples through MemoryStore's boolean
`claim_equivalence` hook and reports the separate selective decision. The
store itself treats a false callback result as unequal; the selective layer
owns abstention. Controls check that source attribution and viewer isolation
hold. Run `python3 -I experiments/store_equivalence_synthetic.py --output
/path/to/new-report.json`. Results apply to these fixed synthetic cases.

All eight fixed examples passed. Three duration conversions were accepted;
the five remaining examples abstained, including different purchases,
different durations, approximate values, multiple durations and negation.
The viewer-isolation and source-attribution controls passed for every example.
The baseline held-out experiment was not rerun with this rule, and no new
held-out performance estimate is available.

## Extended fixed synthetic probe

The extended cases add days, decimals and plural forms, plus changed subject,
location, and time interval. The parser also refuses signed numbers,
fractions, and duration values longer than 16 characters. On the 18 fixed
synthetic pairs, it returned six equivalences and twelve abstentions. It made
zero incorrect merges and missed zero expected equivalences under these case
labels. Source attribution and viewer isolation passed for all 18; the same
sentences were exercised through the MemoryStore callback. [Recorded
results](../experiments/results/store_equivalence_synthetic_extended_2026-12-14.json)

This fixed set is a unit-level probe. It does not estimate performance on the
prior held-out benchmark or establish equivalence for calendar-dependent
units such as months and years.
