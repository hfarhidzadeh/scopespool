# AI-agent consensus answer-format sensitivity

**Frozen on 2026-12-19 by the project owner.** No further AI-agent ballots or adjudication rounds, and no detector splitting or tuning on AI-agent labels. Labels for detector work will come from the human review of the [re-blinded packets](packet_reblinding.md).

This analysis uses the four existing AI-agent ballots and preserves their
provisional provenance. The baseline round-two candidate has nine included
cases and 61 unresolved or excluded cases. Four included cases carry the
original two-agent agreement; the other five met the frozen three-of-four
complete-vote rule. The approved source annotation excludes six of the 61.

## Rule and reproduction

The separate formatting-only rule is stored in
`experiments/consensus_normalization_rule.json`, with SHA-256
`f9f475ba1e1a5302f88945863c875b903c24a91e003895a06404e10ead527239`.
The rule is independent of the prior exact-match rule. It only normalizes
whitespace, explicit valid ISO dates with slash or hyphen separators, standalone
decimal formatting, grouped thousands, and listed unit aliases. It preserves
numbers and units, words, case, signs, currency, scope, other date formats,
and all other punctuation. It does not perform unit conversion or semantic
paraphrasing. Three reviewers must agree on the whole answer, evidence groups,
and directed typed relations after normalization; uncertainties never count
toward admission. The source exclusion remains binding.

Run from the repository root with the pinned dataset and local study files:

```sh
python3 -I experiments/consensus_normalization_apply.py --study-data data \
  --output data/review_2026-12-13/evidence/normalization_candidate_rebuilt.json
```

The command validates baseline packet, ballot, dataset, and source annotation
hashes, reconstructs the previous candidate, checks each citation and relation
with the ballot validator, and refuses to overwrite an existing output.
The original source annotation hash and previous candidate hash are validated
before any new candidate is written. The new candidate SHA-256 is
`a51ed7575b58a842407b3000322ca802e100a92f3b0e29c4a50aef5d3a7cf520`.
Its annotation entries are byte-for-byte equivalent as JSON values to the
baseline annotation entries; the candidate metadata records the rule and audit.

## Result

Normalization admitted **zero** additional cases. Among the 61 excluded cases,
the maximum number of supported and determinate votes agreeing on evidence and
relation structure was four for 3 cases, three for 11, two for 32, one for 14,
and zero for one. For 14 cases, at least three votes agree on the complete
non-answer structure, but fewer than three agree on the full answer even after
the formatting rule. The first two ballots had seven cases flagged only for
answer wording. The machine-readable report lists each case and its maximum
structural and answer agreement counts without reproducing the source text.

The source annotation categories for these 61 cases are 38 current, seven
previous, five both, four context, one latest-event, and six source-excluded.
These groups describe the source snapshot and are not new adjudications.

The candidate retains nine eligible questions across nine mapped families,
with six positive and three negative cases. It falls short of the documented
minimums of 60 eligible questions, 20 positives, 20 negatives, and 30 families.
Detector splitting and tuning remain unavailable under that readiness gate.
Family grouping uses shown sessions and a manually listed scenario map, so it
can miss unseen semantic overlap. The exact formatting sensitivity reports the
limits of the agent ballots, not independently validated answer correctness.

Run the focused formatting and relation tests with:

```sh
python3 -m unittest discover -s tests -p 'test_consensus_normalization_apply.py'
```
