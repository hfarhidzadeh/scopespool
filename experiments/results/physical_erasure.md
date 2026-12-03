# Physical retraction scan

Rerun December 3, 2026, on Python 3.9.6 and SQLite 3.39.5 with store SHA-256 `dd592ed785db8a06598c7a9500ce5ea3dd453429450a698d84ff8453c803d9b6`. All scan outcomes match the previous report; the source hash now includes the singleton prune JSON fallback.

The experiment plants one unique text canary in a source message and a derived memory, then retracts the source. It scans the SQLite database file and any live `-wal` and `-journal` files for those exact bytes before retraction, after retraction, and after a WAL truncate checkpoint. The keyed arm uses a separate one-time-pad database.

| Mode | Keyed | Before retraction | During retraction, before commit | After retraction | After checkpoint |
| --- | --- | --- | --- | --- | --- |
| WAL | No | WAL contains canary | WAL contains canary | WAL contains canary | No scanned file contains canary |
| WAL | Yes | No scanned file contains plaintext canary | No scanned file contains plaintext canary | No scanned file contains plaintext canary | No scanned file contains plaintext canary |
| PERSIST requested | No | Main database contains canary | Main database and rollback journal contain canary | No scanned file contains canary | No scanned file contains canary |
| PERSIST requested | Yes | No scanned file contains plaintext canary | No scanned file contains plaintext canary | No scanned file contains plaintext canary | No scanned file contains plaintext canary |

The public read returned the canary before retraction and ceased returning it afterward in every arm. The JSON records this as `api_control_passed: true`. It separately records `plaintext_present_after_retraction: true` because the unkeyed WAL still contained the canary. That WAL copy persisted until the truncate checkpoint. `secure_delete` covered the main database file in this run. The command's exit status checks the API control; a zero exit status does not assert physical erasure.

The rollback journal was sampled after the retraction transaction had executed its SQL and before that transaction committed. The store opens a new SQLite connection per operation and does not set `journal_mode=PERSIST` on those connections. No rollback journal survived the completed retraction in this run. The test scans exact plaintext bytes. The keyed arm does not test recovery from an old key-file backup or unrelated plaintext copies.

The [JSON record](physical_erasure.json) contains every file-existence and canary scan result, per-arm plaintext presence and file names after retraction, the aggregate plaintext result, and the tested store source hash. Reproduce with `PYTHONPATH=src python3 experiments/physical_erasure.py --output /tmp/physical_erasure.json`.
