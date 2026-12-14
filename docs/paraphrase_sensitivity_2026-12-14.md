# Paraphrase pilot validation and family sensitivity

This diagnostic uses agreement between two AI-agent ballots as its reference.
It is not human adjudication, a validated benchmark, or a full MemoryStore
dispute experiment. The current ballots agree on 44 of 48 relations; ten pairs
are flagged by the comparison worksheet. Six agreeing pairs are `open` and are
counted as abstentions. Sensitivity excludes all flagged pairs.

The runner validates the exact 48 packet IDs, allowed relation values,
usability types, nonempty rationales, reviewer identity distinction, duplicate
JSON keys, and source hashes. It rejects a comparison worksheet that does not
match the packet, ballots, manifest, or source-data hash.

Before calculating any scores, it creates an exclusive family split manifest
and binds it to hashes of the reviewer packet, claim-pair text, both ballots,
comparison worksheet, and coordinator manifest. Reusing that path with
different inputs fails. The deterministic seed is `20261214`; all four pairs
from each of the 12 source families stay together. The recorded split has 8
development families and 4 holdout families, with the full mapping and digest
inside the JSON report and adjacent `.split.json` file.

On the frozen AI-label reference, exact-text matching produced 26 false
disputes and zero false agreements among 38 determinate pairs; six additional
agreeing pairs were open. The 38 determinate cases split into 27 development
and 11 holdout pairs. This split is descriptive only: no model was tuned and
the pair count is too small for a general performance claim. The equivalence
mode copies the ballot-consensus answer and is an oracle consistency check, not
an independent method score.

Run the checked pilot with:

```sh
python3 -I experiments/longmemeval_agent_reworded_disputes.py \
  --output experiments/results/longmemeval_agent_reworded_disputes_2026-12-14.json
```

The command writes a matching `.split.json` before score calculation and
refuses to overwrite either file. Tests cover relation labels, abstention,
malformed/missing fields, duplicate keys, deterministic family assignment,
input mismatch and family leakage.
