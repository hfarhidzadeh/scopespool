# H1 default report provenance

The committed `experiments/results/audience_utility.json` is the original 200-trial H1 default run. Its SHA-256 is `975ea7fe175bcfb5cc03be2108da2880fda43567225454425b62758331ade2a9`. Keep that result as the recorded run. The separately recorded harder H1 workload has its own report.

The Python 3.9 rerun was reported to have identical Markdown and differences only in the last digits of some JSON floating-point values. When this decision was written, the rerun file was not present, so an exact numeric diff could not be made; the 2026-12-17 section below records one. Record a future rerun as `audience_utility_py39_rerun.json` and `.md`, including the Python, SQLite, platform and store source versions alongside both file hashes. Compare integer counts, trial identities, controls, and decision booleans exactly. Compare finite float fields with a declared tolerance of at most `1e-12` absolute and relative, and include the maximum observed difference and affected JSON paths. Keep any differences beyond that tolerance visible in the comparison. The Markdown agreement by itself does not establish exact JSON agreement because its numbers are rounded.

The original report should stay at its current path for existing citations. A documented comparison can cite both immutable records. This decision does not reinterpret the H1 outcome until the numeric comparison is available.

## 2026-12-17 Python 3.9 rerun comparison

The default H1 workload was rerun under Python 3.9.6 (SQLite 3.39.5) from a clean export of commit `8bd6957`. Against the committed JSON, all 86 non-float leaves match exactly, the maximum float difference is 5.3e-15 (limit 1e-12), and the Markdown is byte-identical. Verdict: the recorded rule passes. The H1 outcome is not reinterpreted here.
Files: [audience_utility_py39_rerun.json](../experiments/results/audience_utility_py39_rerun.json), [audience_utility_py39_rerun.md](../experiments/results/audience_utility_py39_rerun.md), [audience_utility_py39_comparison.md](../experiments/results/audience_utility_py39_comparison.md).
