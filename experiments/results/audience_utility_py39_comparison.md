# H1 default report: Python 3.9 rerun comparison

Compared: `audience_utility.json` (committed, SHA-256 `975ea7fe175bcfb5cc03be2108da2880fda43567225454425b62758331ade2a9`)
against `audience_utility_py39_rerun.json` (SHA-256 `eed9d5fce096b20faeb4c91755ef2443cee6fe4cace1bd9ddb2eb11c979f8e42`).

Provenance of the rerun
- Repository commit: `8bd6957f846a3920ab7c205d9e5abadd0c66ef6b`, exported with `git archive HEAD` to a clean directory.
- `src/dynmemory/store.py` SHA-256 of that copy: `dd592ed785db8a06598c7a9500ce5ea3dd453429450a698d84ff8453c803d9b6`.
- Interpreter: `/usr/bin/python3 -I`, Python 3.9.6; SQLite 3.39.5; platform Darwin 22.6.0 (Intel).
- Command: `/usr/bin/python3 -I experiments/audience_utility.py --output <dir>/audience_utility_py39_rerun` (default workload, 200 trials, same settings block as the committed report; the settings subtree matched exactly).
- Runtime: 4 min 40 s.

Comparison (tolerance 1e-12 absolute)
- Leaves compared: 719 (633 floats, 86 non-float).
- Exact mismatches in non-float leaves (integers, booleans, strings, structure, keys, list lengths): 0.
- Maximum absolute float difference: 5.33e-15, at `/summary/utility/by_arm/after-all/mean_shown`.
- Float leaves above 1e-12: 0.
- Markdown: byte-identical (SHA-256 `9ba87a8ce14ae41eebca05b32ca66cf90ca9ced63193148928439cbdc82a9c66` for both).
- Run-specific fields excluded: none. The JSON has only the keys `trials`, `settings`, `summary`, `decision`; it holds no timestamps, runtime, interpreter or version strings, or source hashes, so every leaf was compared.

Verdict against the recorded rule: PASSES. Counts and booleans are exactly equal, and the largest float difference (5.33e-15) is below 1e-12. This comparison does not reinterpret the H1 outcome.
