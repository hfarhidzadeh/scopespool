# Private retention scale benchmark

Embedder: none (lexical search only). Sizes: 4,096 memories / 8 readers; 4 paired repetitions each.

**Acceptance gate: pass.** Pre-registered in the script's docstring; each criterion must hold in every pair.

| Criterion | Pairs held |
| --- | ---: |
| (a) no lock timeouts or lock errors, no unpaired attempts | 4/4 |
| (b) shared and observer results match between arms | 4/4 |
| (c) a retained result for every eligible reader | 4/4 |

**Behavior checks passed in 4/4 paired repetitions.** Silent and private arms compared exact search results, preview and applied prune results, and observer rankings for an overlapping peer, a joint audience, and a disjoint viewer. Each private arm checked the expected retained entries, private row counts, and expiry cleanup. Search and preview comparisons include matched calls that completed in both modes.

**All calls completed in 4/4 pairs.** Lock errors and failed wait times are recorded without retries.

## Fixed workload

Each size starts from a shared synthetic fixture copied into independent WAL databases. Mode order alternates across repetitions. Each pair uses the same queries in both modes. Each arm runs 4 warmup and 24 serial searches. Before and after one applied prune, each reader makes 6 and 3 concurrent searches, respectively, alongside 2 prune previews per phase. The personal list receives 12 timed reads. Cleanup runs with the private access clock advanced 91 days.

The local provisional flags allow private/silent p95 ratios up to 1.30 in serial and 1.35 in the mixed phase, throughput at least 0.80 of silent, at most 1,024 added checkpointed bytes per private row, and at most 50 ms for private cleanup. These flags identify workloads to investigate before planning a release.

## Results by workload

Values are medians across repetitions. Each cell lists silent / private values. Search and preview p50/p95 cover successful calls. Throughput counts successful searches over all elapsed time, including time spent waiting on failed calls.

| Memories / readers | Serial p50 / p95 (ms) | Mixed p50 / p95 (ms) | Successful mixed searches/s | Prune preview p95 / apply (ms) | Personal list p95 (ms) | Cleanup (ms) |
| --- | --- | --- | ---: | --- | ---: | ---: |
| 4,096 / 8 | 35.44, 75.44 / 64.04, 154.52 | 721.07, 1387.10 / 748.99, 1489.32 | 10.62 / 10.72 | 1193.98, 274.09 / 1265.94, 135.05 | 1.99 / 6.82 | 3.79 / 24.41 |

## Availability

| Memories | Pair | Mixed searches completed, silent / private | Private mixed lock wait p95 (ms) | Unpaired search or preview attempts |
| ---: | ---: | ---: | ---: | ---: |
| 4,096 | 1 | 72/72 / 72/72 | n/a | 0 |
| 4,096 | 2 | 72/72 / 72/72 | n/a | 0 |
| 4,096 | 3 | 72/72 / 72/72 | n/a | 0 |
| 4,096 | 4 | 72/72 / 72/72 | n/a | 0 |

## Paired ratios and storage

| Memories | Pair, first arm | Serial p95 ratio | Mixed p95 ratio | Throughput ratio | WAL bytes, silent / private | Added DB bytes / private rows | Added bytes/row | Archived, silent / private | Personal results before / after expiry | Flags missed |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 4,096 | 1, silent | 4.180 | 1.896 | 0.787 | 1,289,592 / 4,025,272 | 110,592 / 447 | 247.4 | 3,510 / 3,510 | 285 / 0 | serial p95, mixed p95, mixed throughput |
| 4,096 | 2, private | 1.571 | 0.894 | 1.131 | 1,289,592 / 4,058,232 | 110,592 / 447 | 247.4 | 3,510 / 3,510 | 276 / 0 | serial p95, cleanup |
| 4,096 | 3, silent | 0.389 | 0.848 | 0.894 | 1,289,592 / 4,000,552 | 110,592 / 447 | 247.4 | 3,510 / 3,510 | 281 / 0 | None |
| 4,096 | 4, private | 3.697 | 1.297 | 0.875 | 1,289,592 / 4,017,032 | 110,592 / 450 | 245.8 | 3,510 / 3,510 | 279 / 0 | serial p95 |

3/4 repetitions missed at least one provisional flag. The JSON report preserves each arm's measurements and individual checks.

Python 3.14.8, SQLite 3.53.4, macOS-13.7.8-x86_64-i386-64bit-Mach-O. Schema 8, store source SHA-256 `d8a515e76d01d326c6a2bea3470dc8b25a0ce9876009ae2d298dccad38f20fa7`. Elapsed time 118.5 s.

The fixture is synthetic and measures one host and runtime. Mixed throughput includes starting workers and waiting for the prune previews. WAL bytes are file sizes before the explicit checkpoint, and checkpointed DB growth includes index and page allocation. Expiry cleanup deletes rows while SQLite retains allocated pages for reuse.

Re-run with `python3 -I experiments/private_retention_scale.py --output /tmp/private_retention_scale`.
