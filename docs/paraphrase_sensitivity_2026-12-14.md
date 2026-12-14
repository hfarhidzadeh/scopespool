# LongMemEval paraphrases and store disputes

The two AI ballots supplied 38 determinate pair labels and six agreed-open
references across 12 source families. Four of the 48 pairs had no shared usable
label. The comparison worksheet flagged those four and the six open pairs.
The seven false disputes under default store matching fell to one under a
selective lexical rule on the four held-out families. That rule also abstained
on seven of the eleven determinate pairs and merged two distinct purchases.

## Pair diagnostic

The case IDs, hashes of the packet, extracted text, ballots, comparison and
coordinator manifest, and family assignments are recorded in the dated report
and adjacent split file. The loader checks reviewer identities and case sets,
and rejects a source question, session or normalized claim present on both
sides of the split. Seed 20261214 assigns eight complete families to
development and four to holdout. Each family contributes four variants.

On all 38 determinate references, the pair diagnostic's exact matcher raised
26 false disputes, detected 12 incompatibilities, and gave zero false
agreements. It made a decision on every pair, including all six references
marked open. The separate oracle arm copies ballot agreement and abstains on
open references. Its accuracy measures internal consistency. [Pair report](../experiments/results/longmemeval_agent_reworded_disputes_2026-12-14.json) · [Frozen family split](../experiments/results/longmemeval_agent_reworded_disputes_2026-12-14.split.json)

## Held-out MemoryStore experiment

Each trial writes the original texts as attributed source messages and cites
them in claims asserted by two equal-authority store reporters. This permits a
cross-writer dispute even when both source passages use the same first-person
speaker. The two reporters model independent statements about the same topic.
The source speaker, wording and displayed conversation date come from the
blinded packet. Each pair gets a fresh store.

The default arm puts both claims on one key and calls the store's standard
`disputes` method. The scoped exact arm assigns each claim its own key from
the first-person speaker, supported calendar expressions anchored to the
conversation date, and explicit place qualifiers. Clear differences on
comparable axes distinguish compatible claims. Partial scope information
permits abstention. The third arm keeps that routing and passes a
`claim_equivalence` callback to the store. It compares content-word overlap,
polarity and small numeric expressions. It can withhold a decision when the
scope or values are insufficient. The report retains the store's raw open
disputes alongside the selective readout. A reference marked open describes
the ballot judgment. A model abstention records a decision the method
withheld.

The lexical fit used 29 agreed development cases, comprising 27 determinate and
two open references. Fitting evaluated four overlap thresholds with +1 for a
correct relation or abstention on open, −2 for an incorrect answer and zero
for abstention on a determinate case. Ties favor the stricter threshold. The
frozen winner was 0.45. The holdout received that same rule with no additional
fitting. [Frozen method and development scores](../experiments/results/longmemeval_reworded_store_2026-12-14.method.json)

Each arm ran on the same 16 held-out pairs. Eleven had a determinate
reference, four were open and one lacked an agreed usable reference. The
false-dispute and false-merge columns count errors among the eleven. No arm
called an incompatible pair equivalent.

| Method | Decisions on determinate | Correct four-way relation on determinate | False disputes | Distinct claims merged | Abstentions on open | Abstentions on missing reference |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Store exact | 11/11 | 4/11 | 7 | 0 | 0/4 | 0/1 |
| Scoped exact | 10/11 | 4/11 | 6 | 0 | 2/4 | 0/1 |
| Scoped lexical | 4/11 | 2/11 | 1 | 1 | 4/4 | 1/1 |

The lexical method recognized zero of the three equivalent references. Its
two correct relation decisions identified one incompatibility and one pair of
distinct compatible claims. On the binary question of whether to dispute a
pair, three of its four decisions were correct. Its tennis-equipment merge counts as a correct
binary decision because the distinct purchases can coexist. It is an error
at the relation level. The family results identify both committed errors.

| Held-out family | Determinate references | Lexical decisions on determinate | Correct relation | Error |
| --- | ---: | ---: | ---: | --- |
| Bookshelf | 3 | 0 | 0 | All three abstained |
| Commute | 3 | 1 | 0 | P002, equivalent duration expressed in different units |
| Tennis racket | 3 | 1 | 0 | P033, racket and shoes bought at a similar location |
| Theater | 2 | 2 | 2 | Both decisions correct |

The full reader saw two correctly attributed sources in 16/16 trials per
method. The limited reader's claims, dispute table and left source stayed
identical after the second claim arrived from a restricted channel in all
16/16 trials per method. An administrator's restatement closed all applicable
raw disputes, 16/16 under store exact, 12/12 under scoped exact and 11/11 under
scoped lexical. The JSON includes all 16 case outcomes, per-family confusion
tables, and control denominators. [Store report](../experiments/results/longmemeval_reworded_store_2026-12-14.json)

The cohort has four held-out families, AI-derived reference labels and staged
reporters. Scope extraction covers selected first-person, relative-date and
place expressions. The caller supplies candidate pairs on a common topic.
The raw store comparison returns a boolean, so the experimental readout owns
abstention and detects distinct scopes. These results characterize this fixed
pilot.

## Reproduction

Run from the repository root with the December 13 study data. Set `study_data`
to the parent of `review_2026-12-13`. The commands use a fresh output directory.

```sh
study_data="$PWD/data"
outdir=$(mktemp -d)
python3 -I experiments/longmemeval_agent_reworded_disputes.py \
  --study-data "$study_data" --output "$outdir/diagnostic.json"
python3 -I experiments/longmemeval_reworded_store.py freeze \
  --study-data "$study_data" --split "$outdir/diagnostic.split.json" --output "$outdir/method.json"
python3 -I experiments/longmemeval_reworded_store.py evaluate \
  --study-data "$study_data" --split "$outdir/diagnostic.split.json" \
  --method "$outdir/method.json" --output "$outdir/store.json"
python3 -m unittest discover -s tests -p 'test_longmemeval*reworded*.py'
```
