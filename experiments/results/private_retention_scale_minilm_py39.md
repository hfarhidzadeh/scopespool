# Private retention scale benchmark

Embedder: minilm (SentenceTransformerEmbedder, all-MiniLM-L6-v2, hybrid search; each arm embeds the fixture at its first observer read, before any timed call). Sizes: 256 memories / 2 readers, 1,024 memories / 4 readers, 4,096 memories / 8 readers; 1 paired repetition each.

**Acceptance gate: pass.** Pre-registered in the script's docstring; each criterion must hold in every pair.

| Criterion | Pairs held |
| --- | ---: |
| (a) no lock timeouts or lock errors, no unpaired attempts | 3/3 |
| (b) shared and observer results match between arms | 3/3 |
| (c) a retained result for every eligible reader | 3/3 |

**Behavior checks passed in 3/3 paired repetitions.** Silent and private arms compared exact search results, preview and applied prune results, and observer rankings for an overlapping peer, a joint audience, and a disjoint viewer. Each private arm checked the expected retained entries, private row counts, and expiry cleanup. Search and preview comparisons include matched calls that completed in both modes.

**All calls completed in 3/3 pairs.** Lock errors and failed wait times are recorded without retries.

## Fixed workload

Each size starts from a shared synthetic fixture copied into independent WAL databases. Mode order alternates across repetitions. Each pair uses the same queries in both modes. Each arm runs 4 warmup and 24 serial searches. Before and after one applied prune, each reader makes 6 and 3 concurrent searches, respectively, alongside 2 prune previews per phase. The personal list receives 12 timed reads. Cleanup runs with the private access clock advanced 91 days.

The local provisional flags allow private/silent p95 ratios up to 1.30 in serial and 1.35 in the mixed phase, throughput at least 0.80 of silent, at most 1,024 added checkpointed bytes per private row, and at most 50 ms for private cleanup. These flags identify workloads to investigate before planning a release.

## Results by workload

Values are medians across repetitions. Each cell lists silent / private values. Search and preview p50/p95 cover successful calls. Throughput counts successful searches over all elapsed time, including time spent waiting on failed calls.

| Memories / readers | Serial p50 / p95 (ms) | Mixed p50 / p95 (ms) | Successful mixed searches/s | Prune preview p95 / apply (ms) | Personal list p95 (ms) | Cleanup (ms) |
| --- | --- | --- | ---: | --- | ---: | ---: |
| 256 / 2 | 27.35, 28.88 / 30.14, 34.71 | 47.53, 155.28 / 51.16, 69.46 | 37.57 / 42.77 | 100.08, 8.79 / 17.70, 7.61 | 2.11 / 3.92 | 1.01 / 2.83 |
| 1,024 / 4 | 67.35, 70.59 / 70.44, 74.23 | 346.37, 637.43 / 395.28, 546.20 | 13.11 / 11.78 | 122.69, 26.95 / 133.62, 30.94 | 1.26 / 4.42 | 1.68 / 3.66 |
| 4,096 / 8 | 227.71, 321.44 / 232.99, 259.11 | 3160.50, 4470.02 / 3608.57, 7076.64 | 2.99 / 2.21 | 1262.04, 117.94 / 1396.57, 554.44 | 2.95 / 9.06 | 3.97 / 11.77 |

## Availability

| Memories | Pair | Mixed searches completed, silent / private | Private mixed lock wait p95 (ms) | Unpaired search or preview attempts |
| ---: | ---: | ---: | ---: | ---: |
| 256 | 1 | 18/18 / 18/18 | n/a | 0 |
| 1,024 | 1 | 36/36 / 36/36 | n/a | 0 |
| 4,096 | 1 | 72/72 / 72/72 | n/a | 0 |

## Paired ratios and storage

| Memories | Pair, first arm | Serial p95 ratio | Mixed p95 ratio | Throughput ratio | WAL bytes, silent / private | Added DB bytes / private rows | Added bytes/row | Archived, silent / private | Personal results before / after expiry | Flags missed |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 256 | 1, silent | 1.202 | 0.447 | 1.138 | 700,432 / 1,586,232 | 40,960 / 164 | 249.8 | 219 / 219 | 126 / 0 | None |
| 1,024 | 1, silent | 1.051 | 0.857 | 0.898 | 2,690,392 / 4,132,392 | 65,536 / 266 | 246.4 | 877 / 877 | 179 / 0 | None |
| 4,096 | 1, silent | 0.806 | 1.583 | 0.739 | 2,401,992 / 931,152 | 106,496 / 447 | 238.2 | 3,510 / 3,510 | 281 / 0 | mixed p95, mixed throughput |

1/3 repetitions missed at least one provisional flag. The JSON report preserves each arm's measurements and individual checks.

Python 3.9.6, SQLite 3.39.5, macOS-13.7.8-x86_64-i386-64bit. Schema 8, store source SHA-256 `d8a515e76d01d326c6a2bea3470dc8b25a0ce9876009ae2d298dccad38f20fa7`. Elapsed time 179.2 s.

The fixture is synthetic and measures one host and runtime. Mixed throughput includes starting workers and waiting for the prune previews. WAL bytes are file sizes before the explicit checkpoint, and checkpointed DB growth includes index and page allocation. Expiry cleanup deletes rows while SQLite retains allocated pages for reuse.

Re-run with `python3 -I experiments/private_retention_scale.py --output /tmp/private_retention_scale`.
