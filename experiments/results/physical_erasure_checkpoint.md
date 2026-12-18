# Physical retraction scan with checkpoint_after_retraction

Run on Python 3.9.6 and SQLite 3.39.5 with store SHA-256 `e58b5a0afa3186889d20b61b1271fb1a6a13c69520bfd3f417e2ca74b02576d7`. The setup matches the [default report](physical_erasure.md), except that every store is opened with `checkpoint_after_retraction=True`. After the retraction transaction commits, the store runs `PRAGMA wal_checkpoint(TRUNCATE)` on a new connection if the database is in WAL mode.

| Mode | Keyed | During retraction, before commit | After retraction | Last checkpoint |
| --- | --- | --- | --- | --- |
| WAL | No | WAL contains canary | No scanned file contains canary | not busy, WAL truncated |
| WAL | Yes | No scanned file contains plaintext canary | No scanned file contains plaintext canary | not busy, WAL truncated |
| PERSIST requested | No | Main database and rollback journal contain canary | No scanned file contains canary | not run (not WAL) |
| PERSIST requested | Yes | No scanned file contains plaintext canary | No scanned file contains plaintext canary | not run (not WAL) |

Result: `plaintext_present_after_retraction` is `false` in every arm, and `api_control_passed` is `true`. Without the option, the unkeyed WAL arm kept the canary in the `-wal` file after retraction (default report). The checkpoint is best effort: if another connection holds a read snapshot, it reports busy and the WAL is not truncated. That case is covered in `tests/test_wal_checkpoint.py`, not in this run, where no other connection held the WAL at retraction time. Only exact plaintext bytes in the database, `-wal` and `-journal` files were scanned.

Reproduce with `PYTHONPATH=src python3 experiments/physical_erasure.py --checkpoint-after-retraction --output experiments/results/physical_erasure_checkpoint.json`. The [JSON record](physical_erasure_checkpoint.json) has the scan results.
