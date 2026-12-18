# Private retention for named viewers

The first increment gives a named reader a personal list of recently used memories after ordinary shared pruning. It uses the original memory rows and applies the reader's current channel and source visibility. Shared search, history, claims, and pruning continue to use the shared lifecycle.

```python
reader = store.for_viewers("alice")  # the trusted caller supplies the identity
reader.search("launch checklist", record_private_access=True)
# Later, after an administrator runs shared pruning:
for item in reader.list_retained_memories():
    print(item.memory.content)
```

## Reader and audience

- The trusted local Python caller binds a reader with `store.for_viewers(member_id)` and uses `reader.search(query, record_private_access=True)` to track returned memories for that member. The option requires a single named viewer. A group audience and an administrative search without viewers have no private tracking actor.
- Omit `record_access` when using `record_private_access=True`. An explicit `record_access=True` chooses shared tracking. An explicit `record_access=False`, or a named read with both options omitted, leaves the retention state alone.
- The tracked search returns the ordinary search results. An authorized singleton reader calls `reader.list_retained_memories()` to retrieve their personal list. Each item holds the archived memory and the reader's private count and timestamp. Standard search results, `get_memory`, `history`, and shared lists do not include those counts or timestamps.
- The Unix socket server exposes private retention only for the token's member: `search` takes a boolean `record_private_access`, and `list_retained_memories` takes only `limit`. Both refuse any audience (even one made of the caller's own token) and any `member_id` or `viewers` argument, because choosing an actor from a requested audience or accepting an arbitrary actor ID from a client would allow activity attribution to the wrong member. `ScopeSpoolClient.list_retained_memories()` is the client call.
- The CLI offers `search --private` and `retained`, each with exactly one member in `--viewers`. The CLI is a trusted local caller: whoever runs it can name any viewer, so it is not an authentication boundary; the server is.

## Lifecycle and migration

- A private counter is keyed by member and memory ID, with one row per pair. A tracked search ranks in a read transaction, so it never holds SQLite's write lock while ranking. It then increments the returned rows in a separate short write transaction, which first checks each row again: the reader must still be a current member of its channel, its sources must still be visible and not retracted, and it must not be stale or archived other than by pruning. A row pruned between the two transactions is still counted, the same outcome as if the read had finished first. A row superseded in between is counted too; the claim view hides it from the personal list. Shared counted reads (`record_access=True`, and the default for reads without viewers) use the same split, but a memory pruned in between gains no shared count, so the prune wins that race; this was accepted because applied prunes are rare administrative actions (`tests/test_shared_access_transactions.py`). A 90-day window from the last private access bounds how long a counter can qualify a memory for the personal list. Listing the collection does not renew it.
- Ordinary administrative pruning marks an archive as a prune. Its decision still uses the existing shared activity and policy. A private list includes a pruned row only while its counter is fresh and the row is currently visible and has not been superseded in this viewer's claim view. It does not restore or re-rank that row in shared search.
- A member leaving a channel clears their counters for memories in that channel and memories sourced from it. Rejoining starts a new interval of private use. Retraction deletes counters for invalidated derivations in the same transaction as clearing their text. A rebuild has its own ID and starts without inherited activity. Administrative restore clears the prune mark so the row leaves the personal list while active. Physical memory deletion would cascade to the counter row.
- A schema upgrade from version 7 creates an empty counter table and a nullable prune marker. Historic shared counters remain attributed to the shared memory, and pre-upgrade archives lack the new prune marker. The upgrade leaves existing text, vectors, keys, and links in place.
- A real prune can drop expired private counter rows. All retention comparisons use UTC timestamps, and a simulated prune date is used only for shared decisions. The personal list does not copy contents, embeddings, or query text. An optional keyed backup still has the existing content-key behavior. Database backups contain private counter metadata, so protect them with the same trust boundary as the database file. A member-facing guarantee covers returned results under store authorization and excludes file-owner inspection and resource timing.

## Verification

Use a fixture with a query-visible memory eligible for shared pruning and compare two runs that differ only in one member's decision to track their access. Shared previews and outcomes must match. After pruning, only the tracking member should have a personal entry with their own metadata. The untracked member, a disjoint member, and a shared group must have the same results and metadata in both runs.

`tests/test_per_viewer_retention.py` includes the paired comparison over 500 seeds. It compares observer search results, history and lists, their personal lists, and shared prune previews and outcomes. It also checks expiration, leave and rejoin, source-channel departure, retraction, restore, migration, and concurrent increments.

The [post-split experiment](../experiments/results/private_retention_verification_post_split.md)
repeats the [original verification](../experiments/results/private_retention_verification.md)
on revision `8140298`, after both private and shared reads moved counting into a
separate transaction. All six checks passed on each of 500 seeds. On the
256-memory measurement fixture, both arms pruned the same 219 memories.
The tracking reader retained 34 entries and the silent reader retained zero.
After expiry both lists were empty, and cleanup removed all 160 private rows.

`tests/test_private_retention_races.py` runs events between ranking and
recording: the reader leaving the memory's channel or its source channel, a
source retracted, a prune, an archive that is not a prune, and a supersession.
It also checks that another connection can take the write lock while ranking
runs; before the split that check failed with "database is locked".

The [scale benchmark](../experiments/results/private_retention_scale.md)
(256, 1,024 and 4,096 memories with 2, 4 and 8 readers, four paired
repetitions each) has an acceptance gate fixed in the script before the rerun:
no lock timeouts or lock errors, matching shared and observer results between
silent and private arms, and a retained result for every eligible reader. The
gate passed in 12 of 12 pairs. The pilot, run before the split, had two lock
timeouts in 288 private mixed searches at 4,096 memories and eight readers
([pilot report](../experiments/results/private_retention_scale_run1_superseded/private_retention_scale.md)).
After the split, private and silent mixed p95 latencies were within 6% of each
other at 4,096 memories, but both arms took about 5.6 s at p95 under eight
concurrent readers, and one of 12 repetitions missed a provisional performance
flag.

Three more runs on the version that also splits shared counted reads (commit
bad83c8) all passed the gate in 12 of 12 pairs:
[Python 3.9 / SQLite 3.39](../experiments/results/private_retention_scale_py39.md),
[the same with the n-gram embedder](../experiments/results/private_retention_scale_ngram_py39.md)
and [Python 3.14 / SQLite 3.53](../experiments/results/private_retention_scale_py314.md).
No run had a lock error. Private tracking costs some throughput: at 1,024 and
4,096 memories it was 7–26% lower than silent on Python 3.14 and 0–32% lower
on 3.9, and at 256 memories it adds about 3 ms per search (p95 6.2 against
9.5 ms on 3.14), consistent with the extra write transaction. Missed
provisional flags (4, 0 and 5 of 12) fall on both sides of a ratio of 1,
including pairs where silent ran first, so they look mostly like noise; the
machine's load average was about 4 to 16 with an editor open. Hybrid ranking
is about 3.5 times slower serially (p95 319 against 96 ms at 4,096), and
Python 3.14 is a little faster serially but no better under concurrency, both
in line with per-search Python work over every visible memory being the main
cost. The performance flags are provisional.

Search ranks from a few columns per visible memory and builds full memories
only for the results, and prune scores from a few columns and builds full
memories only for its candidates. An equivalence test
(`tests/test_lean_scan.py`) compares rankings, scores, links, prune previews
and applied prunes with the earlier implementation across randomized stores;
it compares against commit 8140298 and skips where that commit is absent, as
in CI's shallow checkout. Alternating the two versions in one sitting at
4,096 memories with eight readers, serial search took 83–105 ms against
238–360 ms (median), concurrent p95 fell from 7.4–9.5 s to 4.0–4.6 s, and
concurrent throughput rose from 1.7–2.0 to 3.3–3.7 searches/s. The machine was
loaded, so only the ratios are meaningful. Prune preview alone was unchanged
(256 against 253 ms with 3,385 candidates); most of its cost is building the
candidates themselves.

Three further speedups keep results identical. Vector scoring sums only the
query's non-zero dimensions (an exact 0.0 term changes no sum, plain or
compensated, so scores stay bit-identical), keyed stores read their pads in
batches instead of one query per memory, and `prune(details=False)` returns
`PruneSummary` items (id, score, kind, importance, last activity) without
reading content; an applied prune writes the same changes either way, and the
default is unchanged. `tests/test_store_speedups.py` compares searches, prune
previews, summaries and the database after an applied prune with commit
47e4489 in eight configurations (no embedder, n-gram, n-gram with
`min_similarity` -1, a 64-dimension dense embedder, each keyed and not), with
channels, viewers, retractions and missing or truncated pads; two planted
faults (a dropped query dimension and a misaligned pad) are caught.

The scale benchmark was rerun on that store (SHA-256 `40258276…`) with Python
3.9 / SQLite 3.39, the machine kept awake and nothing else heavy running:
[lexical](../experiments/results/private_retention_scale_speedups_py39.md) and
[n-gram](../experiments/results/private_retention_scale_speedups_ngram_py39.md).
Both passed the gate in 12 of 12 pairs. Against the bad83c8 runs above, which
predate lean scan as well, the silent arm at 4,096 memories and eight readers
went from 86.8 to 30.0 ms serial p50 and 4.85 to 9.08 concurrent searches/s
(lexical), and from 302.9 to 80.4 ms and 1.76 to 4.84 searches/s (n-gram); the
n-gram run took 217 against 549 s. These gains combine lean scan and the
speedups above. The prune previews run alongside eight readers did not get
faster (p95 about 3.6–5.7 s, varying between runs); the benchmark asks for full
details. Provisional flags were missed in 5 of 12 lexical pairs, on both sides
of a ratio of 1; with faster searches, noise is a larger share of each ratio.

Those previews were slow because of the GIL, not SQL. Python's sqlite3 module
releases and retakes the GIL on every row step; a profile of one preview
alongside eight readers showed 2.5 s wall for 366 ms of CPU. Prune now reads
its scoring columns as one JSON array per (importance, confidence) group and
its candidates and their pads as one JSON value each, so a preview takes a
handful of steps instead of one per row. Floating-point columns stay native
values, since SQLite 3.39's JSON text can round them; stores without the JSON
functions use the row-by-row path. `tests/test_prune_details.py` compares
previews, summaries and applied prunes with commit f74a30c in several store
configurations, checks that the JSON path builds the same memories as the
row reader field by field, and catches four planted faults. `prune --summary`
exposes `details=False` in the CLI.

[Alternating f74a30c and the new store in one sitting](../experiments/results/private_retention_prune_ab/)
(Python 3.9, two runs each, all passing the gate) at 4,096 memories and eight
readers, silent / private arm:

| | f74a30c | new |
| --- | --- | --- |
| Prune preview p95 alongside readers (ms) | 2,266–3,358 / 2,707–2,881 | 117–123 / 122 |
| Applied prune (ms) | 214 / 204–240 | 104–110 / 110–134 |
| Mixed searches/s | 12.1–14.5 / 12.4–13.7 | 13.7–14.6 / 14.3–15.2 |
| Serial search p50 (ms) | 36–39 / 41–42 | 39–44 / 42–43 |

Previews are about 20–28 times faster alongside readers and applied prunes
about twice as fast; search changes little, and its ranges overlap. Full
reruns on the new store (SHA-256 `7f427634…`) passed the gate in 12 of 12
pairs on [Python 3.9](../experiments/results/private_retention_scale_prune_json_py39.md),
[Python 3.14](../experiments/results/private_retention_scale_prune_json_py314.md)
and [with `--prune-summaries`](../experiments/results/private_retention_scale_prune_summaries_py39.md)
(preview p95 91–96 ms with full details, 46 ms with summaries). Their
searches per second are higher than the earlier recorded runs mostly because
of the sitting: f74a30c itself measured 12–14.5 searches/s in the alternating
runs, against 9.1 in its recorded run. Provisional flags were missed in 4, 4
and 5 of 12 pairs, on both sides of a ratio of 1. The machine's load average
was about 5 to 12 with an editor and a browser open.

Keyed claim replay now fetches its content pads in batches. Full prune detail
reads split large candidate sets into bounded JSON chunks and retry with
smaller chunks if SQLite rejects a value for length. The lowered-limit
regression in `tests/test_prune_large_keyed.py` exercises this path with
24 candidate texts and compares the applied prune with the row-reader
reference. The keyed-claim test checks missing pads, damaged pads and audience
visibility. These changes address the size ceiling for candidate detail
reports while preserving the existing prune order and transaction.

The [authenticated socket benchmark](../experiments/results/private_retention_socket.md)
runs the scale benchmark's three sizes through a separate CLI server process
with signed tokens, with two prune previews alongside the concurrent calls.
Its gate was fixed in the script's docstring on 2026-11-26: every request
completes; silent and private arms return identical searches, observer probes,
previews and applied prune; each private reader's list equals its own archived
results and silent lists are empty; and no other member gains a list or a
private row. The first recorded run under that gate
([run 2](../experiments/results/private_retention_socket_run2_superseded/private_retention_socket.md))
failed: 3 of 1,512 requests, silent and private, were refused with
`ConnectionRefusedError` at 4,096 memories and eight readers. The client opens
a connection per call, and socketserver's default listen queue of 5
overflowed while request threads held the GIL. The server now uses
`socket.SOMAXCONN`, and `tests/test_auth_server.py` checks that 32
connections wait in the queue (it fails with the old size). Run 3, on the
same store with only that change, passed all four criteria in 12 of 12 pairs
(1,512 of 1,512 requests). At 4,096 memories and eight readers, concurrent
throughput was 7.4–10.3 calls/s and p95 1.4–1.7 s in both arms. A fault that
records private access for the wrong member failed the attribution criteria in
2 of 2 pairs ([fault report](../experiments/results/private_retention_socket_fault.md)).

The server now answers malformed requests instead of failing inside the store
or dropping the thread: a text argument that is not a string, or holds a NUL
character, gets an error naming the argument; deeply nested JSON is refused as
invalid JSON instead of raising `RecursionError`; and a client that hangs up or
resets mid-request is let go quietly. `tests/test_server_faults.py` sends such
requests over a real socket; before the fix 4 of its 13 tests failed. The
benchmark's server boot now restores Python's SIGINT handler, because a shell
starts background jobs with SIGINT ignored and the benchmark's server then
never stopped (this happened before these changes too), and `serve` prints
its ready line inside the block that catches Ctrl-C. A
[rerun on the new store](../experiments/results/private_retention_socket_server_checks.md)
passed all four criteria in 12 of 12 pairs (1,512 of 1,512 requests); at 4,096
memories and eight readers throughput was 7.3–8.8 calls/s and p95 1.4–1.6 s,
close to run 3. `--persistent-client` keeps one connection per member; in an
informal comparison it saved about 0.4 ms per call but search p95 was worse on
a loaded machine, so the client still opens a connection per call.
An earlier socket run at two sizes without a fixed gate is kept in
`experiments/results/private_retention_socket_run1_superseded/`.

## December scale, runtime and erasure results

These runs use the store snapshot `d8a515e7…` unless noted, on one host with synthetic fixtures. They are local measurements, not guarantees.

- [MiniLM scale](../experiments/results/private_retention_scale_minilm_py39.md): one pair per size (256/2, 1,024/4, 4,096/8 memories/readers), Python 3.9.6, hybrid search. All three pairs passed the correctness, availability and private-retention gate. At 4,096/8, mixed throughput was 2.99 silent and 2.21 private searches/s, and one pair missed the mixed p95 and throughput flags. One pair per size is a timing sample only. [Note](../experiments/results/private_retention_scale_minilm_py39_note.md)
- [Free-threaded Python 3.14.10 at 4,096/8](../experiments/results/private_retention_scale_py314t_4096.md): four pairs passed the gate. Median mixed throughput was 53.22 silent and 48.30 private searches/s; 3 of 4 pairs missed a provisional timing flag.
- [Matched regular Python 3.14.8](../experiments/results/private_retention_scale_py314_matched_4096.md): four pairs passed the gate, at 10.62 silent and 10.72 private searches/s; 3 of 4 pairs missed a flag. The free-threaded run handled about five times as many searches per second, but the two builds differ in patch version as well as GIL mode ([note](../experiments/results/private_retention_scale_py314t_4096_note.md)).
- [Search profile](../experiments/results/private_retention_search_profile_py39_2026-12-13.md): at 4,096 memories, lexical scoring took about 56.6% of the one-reader wall time. With eight readers, the first reader spent 27.866 s in SQLite `fetchall`, which includes scheduling waits. The profile is a single-process observation, not a causal split.
- [Physical erasure scan](../experiments/results/physical_erasure.md): the API stopped returning the retracted canary in every arm, and `secure_delete` covered the main file. In the unkeyed WAL arm the canary stayed in the live WAL until a truncate checkpoint. The keyed arm showed no plaintext in scanned files. It does not test old key-file backups or unrelated copies.
