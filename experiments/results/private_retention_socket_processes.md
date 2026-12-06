# Socket server process comparison

This prototype ran the production CLI server on one shared SQLite WAL fixture using one or two independent server processes and separate Unix socket paths. Eight signed-token clients each made 12 concurrent lexical searches. The run used 1,024 memories, then applied the same administrative prune and checked each client's personal list. Source hashes, errors and latency distributions are in [the JSON record](private_retention_socket_processes.json).

| Server processes | Read mode | Searches | p95, ms | Completed searches/s | Pruned memories | Personal lists |
| ---: | --- | ---: | ---: | ---: | ---: | --- |
| 1 | Silent | 96/96 | 581.97 | 18.11 | 877 | Empty as expected |
| 2 | Silent | 96/96 | 249.95 | 59.30 | 877 | Empty as expected |
| 1 | Private | 96/96 | 742.13 | 19.73 | 877 | Expected IDs and counts |
| 2 | Private | 96/96 | 195.28 | 61.44 | 877 | Expected IDs and counts |

All four arms completed 8/8 personal list calls. Search outputs matched exactly across process counts and read modes. The throughput ratio was 3.27 in silent mode and 3.11 with private tracking. These are one local repetition per arm, in a fixed order, so warm caches and background load can affect the ratios. The administrative prune ran after the timed concurrent searches. Python 3.9.6, SQLite 3.39.5.

Each server process owns its own `TokenAuthority`. Revocations stored in one process are invisible to the other. Production process workers need shared, persistent revocation before this layout can serve clients. This benchmark measures search concurrency on a shared WAL file and does not establish a safe production worker design.

Reproduce with `python3 -I experiments/private_retention_socket_processes.py --output /tmp/private_retention_socket_processes.json` on a host that permits local Unix sockets. The `--smoke` option uses 256 memories.
