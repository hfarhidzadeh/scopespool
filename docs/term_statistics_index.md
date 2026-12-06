# Decision on a lexical term index

**2026-12-06 recommendation: continue to defer a production persistent index.** The lean paths have now been measured. Lexical scoring remains a candidate for optimization, but the concurrent search profile and runtime comparisons justify completing the process-worker work before adding a second persistent representation of memory text. This recommendation does not claim an index would be ineffective: the small serial profile crosses the earlier scoring-share trigger below. It makes the next decision depend on a measured end-to-end benefit and the atomicity/erasure requirements, rather than the isolated prototype's timing.

**Historical decision, 2026-11-26.** Defer an index until the lean search and prune paths are measured on the same Python 3.9 workload. At 1,024 memories, the then-current server handled about 21–23 concurrent searches/s with four authenticated clients in both retention modes. The scratch prototype's roughly 9–12 ms measured lexical scoring on a prebuilt index. It excluded index construction, updates, decryption, graph retrieval, and socket traffic. [Python 3.9 scale workload](../experiments/results/private_retention_scale_py39.md) · [Socket measurements](../experiments/results/private_retention_socket.md)

## Evidence available on December 6

The following are historical measurements, not new runs of the current store. The inspected `store.py` SHA-256 is `dd592ed785db8a06598c7a9500ce5ea3dd453429450a698d84ff8453c803d9b6`. No benchmark or index implementation was run for this decision update.

| Evidence | Store SHA-256 prefix | Implication and limit |
| --- | --- | --- |
| [Lean-search scale run](../experiments/results/private_retention_scale_speedups_py39.md) | `40258276` | At 4,096 memories, median serial p95 was 43.84 ms silent / 39.36 ms private, below the earlier 50 ms trigger. Mixed p95 was still 1.66–1.68 s. |
| [Prune JSON scale run](../experiments/results/private_retention_scale_prune_json_py39.md) | `7f427634` | At 4,096 memories, serial p95 was 41.12 / 43.11 ms and mixed p95 1.25 / 1.23 s. This later fixture passed 12/12 pairs; it is not a controlled attribution of every change since the lean run. |
| [Concurrent search profile](../experiments/results/private_retention_search_profile_py39.md) | `d8a515e7` | Four one-reader searches took 0.326 s wall, with 0.184 s cumulative lexical scoring (about 56%). In one eight-reader thread, `fetchall` accounted for 3.737 s profiler wall time versus 0.287 s lexical scoring. Profiler wall time includes scheduling waits and does not prove which part an index would remove. |
| [Matched runtime comparison](../experiments/results/private_retention_scale_py314t_4096_note.md) | `d8a515e7` | Four pairs at 4,096 memories improved from about 11 to 48–53 mixed searches/s with free-threading. Both correctness gates passed; Python patch versions differ, so this is evidence for runtime concurrency work, not a pure GIL causal estimate. |
| [Socket process prototype](../experiments/results/private_retention_socket_processes.md) | `d8a515e7` | One-to-two-process throughput rose from 18–20 to 59–61 searches/s at 1,024 memories, with exact output agreement. Only one fixed-order repetition per arm was run, and revocations were process-local. It is not a production worker acceptance result. |

The serial profile warrants a bounded index prototype if performance remains insufficient after shared-revocation workers are measured. It does not establish the full fixed-workload scoring fraction: it sampled four searches per reader. The [MiniLM scale sample](../experiments/results/private_retention_scale_minilm_py39_note.md) also uses `d8a515e7` and only one pair per size; its hybrid latency includes query embedding and cannot be assigned wholly to lexical scoring.

Before adopting an index, compare scan and candidate on the same store revision, Python/SQLite versions, fixtures and queries, with four paired repetitions and alternating execution order. Include serial, eight-reader and socket paths; measure writes, retractions, rebuilds, migration time, database/WAL growth and peak memory. Record a target end-to-end latency or throughput improvement before inspecting the candidate results. The prior 50 ms and scoring-share thresholds are reasons to investigate, not an adoption gate by themselves. No performance gain can override the equivalence and erasure gates below.

## What an index would have to preserve

ScopeSpool scores the active memories visible to the entire requested audience, after source visibility, claim resolution, and any kind filter. BM25 uses the size and mean length of that exact collection, including memories with zero matches. Document frequency must come from the same collection. Query coverage includes the weight of missing query terms. Repeated query words, tie ordering by creation time and ID, graph-only hits, and the inputs to rank fusion all affect public results.

For an unencrypted prototype, store a token count per memory and a frequency per distinct token and memory ID. Tokenize the content and memory key with the store's existing tokenizer. Join both index lookups and collection totals to the visible, active IDs within one read snapshot. Membership changes and ordinary prune or restore then take effect at query time. A database-wide count or IDF would change a reader's scores when another channel changes.

Claim resolution is the hard part of that join. `_visible` is SQL, but `_claim_view` removes replaced channel claims in Python after the rows are fetched, and the scan computes collection size, mean length and document frequency only over what remains. An index must exclude the same replaced IDs from all three totals, not only from the result list. Either compute the replaced set first and pass it into the SQL as an exclusion list, or fetch per-ID lengths and postings for the visible set and subtract the replaced IDs' contributions in Python. Each viewer set can see a different replaced set, so the replaced IDs cannot be stored with the postings.

## Writes, migration, and erasure

Build the postings in the transaction that creates a memory. Delete a retracted derivation's postings and length in the same transaction that clears its text and vectors. A rebuild indexes the new ID using only surviving sources. `relate(..., "supersedes")` also changes indexed text: for memories without a channel it copies the older memory's `memory_key` onto a keyless superseding memory, and `_lexical_scores` tokenizes content plus key, so that memory's postings and length must be rewritten in the same transaction. A scan of `store.py` on 2026-11-26 found no other write that changes `content` or `memory_key` (memory creation in `_add_memory`, retraction, and that key copy); archiving, prune, restore, staleness and access counters change only which IDs are visible, which the query-time join handles. An interrupted write must roll back the memory and its index together. Migrate older databases under the same transactional guarantees, and test a failed migration and a successful retry.

Cleartext postings would put source vocabulary in backups of a keyed database, outside the content pads destroyed by retraction. The initial design keeps keyed stores on the scan path. Opening an existing database with a key, restoring a backup, or changing an embedder must preserve the documented erasure behavior. Any future encrypted index needs its own backup and erasure evidence.

The existing erasure checks do not all cover an index. The real-text retraction experiment (`experiments/longmemeval_retraction.py`) searches stored values for distinctive 6-token shingles, so it cannot find single-token postings left behind. The retraction canary experiment (`experiments/audience_retraction_canary.py`) plants unique single tokens and scans for them, so it is the check that would detect leftover postings. It already reads every table listed in `sqlite_master`, so new index tables (including FTS5 shadow tables) would be scanned without changes; a keyed store's separate key file is checked separately.

The [December 3 physical scan](../experiments/results/physical_erasure.md), on current store hash `dd592ed7…`, found unkeyed plaintext in the WAL after retraction until a truncate checkpoint. Therefore the logical all-table canary gate does not establish physical erasure. Any index experiment must scan database pages, WAL and rollback-journal copies for distinctive single-token postings before retraction, after commit and after the checkpoint, and include a deliberately retained-postings fault. Report each stage separately. Existing backup copies are outside a live database transaction and cannot be retroactively erased by deleting an index row. Keeping keyed stores on the scan path is required for the first prototype.

The transactional implementation requirements are:

| Operation | Required index behavior |
| --- | --- |
| Add or rebuild | Insert length and term frequencies for the new memory ID in the same transaction as its text and provenance. Rebuild uses only surviving sources; it must not copy old postings. |
| Source retraction | Remove postings and length for every affected derivation in the same transaction that clears the derived text/vectors. A failed transaction must leave both representations unchanged. |
| Non-channel supersession key copy | Recompute the target's content-plus-key postings and length atomically with the `memory_key` update. |
| Membership, source visibility, prune, restore or claim-resolution change | Select the exact eligible IDs within one snapshot before computing collection length and document frequency; never reuse global or per-reader totals across visibility changes. |
| Migration or tokenizer/schema change | Backfill and publish the index version atomically. Interruptions must leave a scan-capable store; a missing or incompatible index must never silently rank using stale postings. |
| Multiple writers/process workers | Keep postings in the memory database transaction, not a separate asynchronously updated file. Exercise rollback and concurrent-reader cases so readers see either the old complete state or the new complete state. |

Use explicit postings and length tables for an initial unkeyed prototype, with invariant checks for dangling memory IDs, duplicate postings and lengths inconsistent with token counts. An optional scan fallback remains the reference. Audit text/key mutation sites again at implementation time; the source audit below is historical.

SQLite's built-in FTS5 index only gained a `secure-delete` option, which removes forensic traces from the inverted index on delete, in SQLite 3.42.0 (released 2023-05-16). The recorded runtime (Python 3.9.6) uses SQLite 3.39.5, which lacks it; Python 3.14 here uses SQLite 3.53.4, which has it. An FTS5 index is therefore unsafe for erasure on the recorded runtime, and a custom postings table, or a minimum SQLite version of 3.42.0, would be required. [SQLite 3.42.0 release notes](https://www.sqlite.org/releaselog/3_42_0.html)

## Decision criteria

The decision stays with the researcher. A rule that could be adopted before any build, so the outcome is not chosen after seeing it:

- **Revisit threshold.** After the lean scan lands, rerun the Python 3.9 scale workload. Revisit an index only if lexical scoring (`_lexical_scores` plus building the active-memory map) is still more than half of serial search time at 4,096 memories in a cProfile of the benchmark's own query mix, or if serial p95 at 4,096 memories stays above 50 ms.
- **Equivalence tolerance.** An index is acceptable only if, for every query in the comparison suite, it returns the same result IDs in the same order as the scan, and every score field (lexical, coverage, vector, fused, final) differs by at most 1e-9. Any tie broken differently counts as a failure.
- **Erasure.** The canary experiment, whose scan covers every table, must find no retracted token in 100% of trials, and a new fault control (an index that keeps postings after retraction) must fail it.

Reconsider an index if lexical scoring remains a measured bottleneck after the lean changes. Compare search results and all score fields against the scan for different viewers, kinds, repeated and absent terms, retractions, rebuilds, competing claims, and hybrid ranking. Run the existing retention gate and retraction experiments, and inspect postings and document lengths explicitly after retraction. Measure write, rebuild, migration, and storage costs alongside end-to-end search on the same fixtures.

Process workers pose a separate engineering decision. In the recorded socket prototype, revocations lived in each `TokenAuthority` instance. Before serving tokens across workers, shared revocation must have a tested visibility and restart contract. Complete that work and its matched socket measurement, then revisit whether remaining serial or concurrent latency justifies the persistent index.
