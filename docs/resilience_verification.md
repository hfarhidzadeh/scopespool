# Worker and experiment recovery verification

December 13, 2026. These are bounded regression scenarios on the merged
implementation, not a long-running availability or power-loss qualification.
No production source changes were needed.

## Process workers

`test_worker_failure_and_shutdown_preserve_committed_writes_and_restart` uses
two spawned workers and four persistent client connections. Each client first
receives an acknowledgement for a distinct committed write. The test then
holds an independent SQLite write lock while all four clients submit another
write concurrently. It exercises two exits: forcibly killing one worker, and
requesting supervisor shutdown.

Both exits close the client connections, stop and join every worker, and remove
the supervisor's socket. The killed-worker case reports the expected worker
failure. SQLite's integrity check passes; all four acknowledged records remain,
and none of the writes blocked by the lock is present. A fresh two-worker server
then opens the same database and socket path, reads the committed records, and
successfully writes and reads a new record using the surviving token.

The external lock makes pending writes reproducible; this does not inject a
failure halfway through an SQLite commit or establish request exactly-once
delivery. An admitted request that commits before shutdown can still succeed
without its client receiving the response. Existing tests continue to cover
CLI SIGTERM shutdown, audience filtering, persistent-connection revocation and
shared authority failures.

## Audience experiment recovery

`test_killed_process_resumes_durable_prefix_and_matches_uninterrupted_report`
starts a real child process on the small deterministic audience fixture with
the n-gram embedder. After the first query checkpoint has been atomically saved,
the process kills itself with SIGKILL. It cannot execute cleanup or flush Python
buffers on that exit. The test verifies that the checkpoint exists, the final
report does not, and a new process resumes after query one.

The resumed JSON report equals the uninterrupted report exactly, including
rank-based decisions, model/input/source provenance and the determinism result.
Both normal and planted-leak modes pass. This complements the existing
processed/skipped-prefix, identity-mismatch and failed-replace tests. It does
not establish durability across sudden machine power loss.

## Verification

The complete owned audience and process-server suites passed on both Python
3.9 and Python 3.14: 30 tests per interpreter, in 10.8 and 12.2 seconds
respectively. Local Unix socket and subprocess access were enabled. Timing
measurements by the separate benchmark task began only after these tests ended.

Tested production source SHA-256 values:

| File | SHA-256 |
| --- | --- |
| `src/dynmemory/server.py` | `7b62215eabff9fc2a3ea5da6f273808ec9d3cf39546de8d0dafd6fcabe07cc74` |
| `src/dynmemory/auth.py` | `0ebae134bfa15a25b32865aa7f7b560e04d9365c5902883511d8fd3d9007f2fd` |
| `experiments/evermembench_audience.py` | `09316c8620a5c0c4f0a29ad6987e304666cc9d33a22002194d9ad7c5c5ad78e6` |
