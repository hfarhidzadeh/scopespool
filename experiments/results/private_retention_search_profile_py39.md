# Concurrent search profile

The current 4,096-memory fixture was searched with one named reader and then eight named readers. Each reader made four silent lexical searches. The Python 3.9 run used the same fixture and search entry point as the retention scale benchmark, without a concurrent prune. The store source hash and each thread's timings are in the [JSON record](private_retention_search_profile_py39.json).

| Readers | Searches | Wall time | Sum of reader thread CPU |
| ---: | ---: | ---: | ---: |
| 1 | 4 | 0.326 s | 0.275 s |
| 8 | 32 | 4.987 s | 7.519 s |

In the single-reader profile, lexical scoring took 0.184 s cumulative across four calls, with 0.071 s directly in `_lexical_scores`. In one eight-reader thread, `sqlite3.Cursor.fetchall` accounted for 3.737 s of profiler wall time, while its lexical scoring took 0.287 s cumulative. This identifies the visible-memory fetch as the largest delay under eight readers in this run. The profiler times include time waiting to run, so they do not isolate SQLite execution from GIL scheduling or operating-system contention. The summed thread CPU exceeds wall time because the database read and Python scoring overlap across threads.

Run `python3 -I experiments/profile_concurrent_search.py --output /tmp/private_retention_search_profile_py39.json --searches 4` to reproduce the profile on a 4,096-memory fixture.
