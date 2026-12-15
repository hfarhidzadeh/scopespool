# Reproducing the December 14 reports

The normalization candidate, synthetic holdout, consensus audit and readiness
audit were reproduced on December 15 from Git commit
`fc4fb39fdba5fb29030ad8ef22b1eddffac424c6` and the frozen local study data.
Each regenerated JSON file matched its recorded counterpart byte for byte.
The candidate had nine eligible cases. The synthetic holdout returned four
duration-equivalence decisions and 12 abstentions, with its visibility and
attribution checks passing. The existing interpretation and limitations in
the original reports continue to apply.

The [machine-readable verification](../experiments/results/reproduce_followup_2026-12-15.json)
records SHA-256 digests for the compared files and frozen method.

Run with the pinned study data at a location of your choice and a new output
file:

```sh
python3 -I experiments/reproduce_followup.py --study-data data \
  --output /tmp/scopespool-reproduction.json
```

The command uses `git archive` to extract the recorded commit into a temporary
directory. It validates the archived method against the frozen plan and
checks its hash after every run. The local study data must contain the pinned
dataset, packets, ballots, candidate, and family map. The command refuses to
overwrite an output. It needs Git, tar, Python and the historical commit in
the checkout. It returns a nonzero status if any regenerated report differs.

An initial rerun from the live worktree overlapped an edit to the synthetic
method. The original runner validated the method at its start, but wrote the
new method hash into its output after that edit. The case outcomes happened to
match, yet that output did not match the frozen provenance. Extracting the
recorded commit into a temporary directory removes that shared-worktree race;
the post-run hash check detects a change to that copy.
