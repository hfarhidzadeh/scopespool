# Repeated shared-revocation worker benchmark

Four repetitions of the same 1,024-memory, eight-reader workload compare the threaded server with two spawned workers. Every arm performs 96 searches and uses durable shared revocation. The four-arm sequence rotates one position per repetition, placing each arm in every execution position once.

All 16 arms passed: 1,536/1,536 searches and 128/128 personal-list requests completed, outputs matched exactly within every repetition, retention counts matched, all 256 post-revocation checks were refused, and all 16 surviving-token checks succeeded.

| Retention | Server | Median searches/s | Range | Median per-arm p95 ms |
| --- | --- | ---: | ---: | ---: |
| Silent | Threaded | 30.68 | 26.54–31.93 | 470.6 |
| Silent | Two workers | 61.56 | 39.72–77.86 | 342.7 |
| Private | Threaded | 30.87 | 26.46–32.87 | 565.9 |
| Private | Two workers | 57.91 | 47.85–80.26 | 346.1 |

The two-worker median throughput is about 2.01× threaded for silent reads and 1.88× for private reads. The variation is substantial: this is a local four-repetition measurement with cyclic order, not randomized trials or a general throughput guarantee. Correctness controls ran in every arm; setup, prune and revocation probes are outside the search throughput interval.

## Direct token-verification cost

Four repetitions compare an in-memory authority and the shared SQLite authority with identical valid-token verification, alternating authority order. Each reader performs 1,000 checks. The table reports the median of the four per-run means and p95s; it is not a pooled percentile.

| Readers | Authority | Mean check µs | p95 check µs |
| ---: | --- | ---: | ---: |
| 1 | memory | 20.0 | 26.7 |
| 1 | shared_sqlite | 379.7 | 564.6 |
| 8 | memory | 70.7 | 29.6 |
| 8 | shared_sqlite | 2540.3 | 5459.8 |

The single-reader difference is about 0.36 ms per check on this host. Concurrent check latency includes scheduling; a small number of long waits can make a mean larger than p95. These measurements exclude sockets, store operations and search, so they cannot be subtracted directly from end-to-end search latency. The microprofile does not justify caching revocation decisions: subsequent requests must observe a committed revocation.

## Provenance and reproduction

Python 3.9.6; SQLite 3.39.5; macOS-13.7.8-x86_64-i386-64bit; 4 reported CPUs. Other task agents completed their CPU-heavy checks before this measurement. Uncontrolled host activity remains possible.

Store SHA-256: `dd592ed785db8a06598c7a9500ce5ea3dd453429450a698d84ff8453c803d9b6`. Server SHA-256: `7b62215eabff9fc2a3ea5da6f273808ec9d3cf39546de8d0dafd6fcabe07cc74`. All source hashes and raw repetitions are in the [JSON report](private_retention_shared_workers_repeated_2026-12-13.json).

```bash
python3 experiments/private_retention_socket_processes.py --repetitions 4 \
  --verification-samples 1000 \
  --output experiments/results/private_retention_shared_workers_repeated_2026-12-13.json
```
