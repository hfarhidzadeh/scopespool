# Spawned server workers and shared revocation

The threaded server remains the default; since 2026-12-17 it also stops on
SIGTERM like Ctrl-C (`tests/test_serve_sigterm.py`). `serve --workers 2
--revocations /path/to/revocations.db` starts two spawned worker processes
accepting from one owner-only Unix socket. Each worker creates its own
MemoryStore and SQLite connections, and can handle multiple connections in
threads. The supervisor owns the socket pathname and stops the pool if a worker
dies. SIGINT or SIGTERM stops outstanding requests and removes the socket.
Worker startup does not fork live database connections or an initialized
embedding runtime.

Process mode currently requires a file-backed store and the system clock. The
store may have no embedder or an exact `NGramHashEmbedder` (for example
`--embedder ngram`). Its `dimensions`, `n` and `min_similarity` are sent to each
worker as plain values, and each worker rebuilds its own embedder. Subclasses,
`SentenceTransformerEmbedder`, custom embedders, in-memory stores and custom
claim-equivalence callbacks are refused. On the same store, threaded and process
servers return the same result IDs, order and scores
(`tests/test_process_server_ngram.py`). Key-file settings, link carryover,
secure-delete and reader/writer requirements are passed to each worker. This
explicit restriction avoids silently changing store behavior when options
cannot be safely transferred.

## Revocation contract

`TokenAuthority(secret, revocation_path=...)` checks a shared SQLite table on
every token verification, including each request on a persistent socket. The
trusted CLI can revoke with `revoke-token TOKEN --secret-file SECRET
--revocations FILE`; it is not a remote member operation. The default authority
without this option retains its existing instance-local revocation behavior.
Process workers require the shared database.

After construction the database is only ever opened in read-write mode without
creation. If the file is deleted or becomes unreadable, verification refuses
every token with a "revocation database unavailable" storage error (the
remote API answers "internal error", not "authentication failed") and revoking
raises; no replacement file is created. `TokenAuthority(..., create=False)`
refuses a missing file at construction. `revoke-token` refuses a missing file
by default, so a mistyped or rotated path cannot silently drop earlier
revocations; pass `--create` to start a new database deliberately.

The database stores HMAC-derived identifiers of signed nonces, namespaced by
the authority secret. It stores neither raw tokens nor member text. Alternate
base64 encodings of the same signed token do not bypass revocation. Entries
persist across restarts and are intentionally not garbage-collected: expired
tokens are rejected before the lookup, and revoked entries consume space until
an administrator rotates/replaces an authority and its database.

Creation uses mode 0600; existing files must be regular owner-only files.
Symlinks are refused where O_NOFOLLOW is available. Keep the database and its
SQLite journal in a trusted directory owned by the server account. Its path is
an administrative setting and must not point at the memory store. SQLite
serializes concurrent commits; each check opens a fresh read connection so no
process retains a stale revocation cache. SQLite's normal busy timeout applies.
A read error fails the request closed (the remote API returns an internal error),
and a failed revoke raises to its administrative caller rather than claiming
success.

Revocation is checked at request admission. After `revoke` commits, subsequent
checks reject the token in every worker. An operation admitted before that
commit may finish; revocation does not cancel in-flight store transactions.
Other valid tokens for the same member remain usable.

## Socket failure cleanup

A server owns a socket path only after bind succeeds. Bind failures preserve
the original exception; activation/chmod failures close the socket and remove
only the successfully bound path. A failed bind no longer causes cleanup to
raise an AttributeError that masks the original error.

## Measurement

The [December 6 benchmark](../experiments/results/private_retention_shared_workers_2026-12-06.json)
compares the threaded server and two spawned workers on the same 1,024-memory
fixture, eight readers and 96 searches per arm. Every arm uses shared revocation;
search outputs and personal retention counts match exactly, every search/list
call succeeds, and each arm rejects a revoked token on 16 later requests while
accepting a surviving token.

| Mode | Threaded searches/s | Two workers searches/s | Threaded p95 ms | Two workers p95 ms |
| --- | ---: | ---: | ---: | ---: |
| Silent | 25.30 | 72.40 | 754 | 420 |
| Private retention | 31.65 | 74.83 | 614 | 241 |

This is one fixed-order repetition on a shared host. It establishes behavior
and a directional speed comparison, not a general throughput guarantee. The
historical process prototype used separate sockets and local revocation, so its
timing is not a controlled before/after comparison with this run.

Tests cover revocation persistence and encoding aliases, fail-closed storage
errors, file permissions, bind/activation failures, eight persistent connections
to the two-worker server, audience filtering, CLI revocation, unaffected tokens
and clean SIGTERM shutdown. Existing authorization and malformed/slow-client
regressions were also run.

## Worker failure

`tests/test_worker_death.py` kills a one-worker pool with SIGKILL while a write is held up behind a SQLite write lock taken by the test. The client call fails instead of returning a result: the connection closes with no reply, so the stock client raises a `ConnectionError` (`ServerClosedError`, "server closed the connection without a complete reply"), or the operating system's own connection error if the connection was reset. Neither is a `ValueError` or a `RemoteError`. The supervisor then raises `RuntimeError("a server worker exited")` and stops the other workers, and the socket file is removed once the caller runs `server_close`. The interrupted write was not committed, so the store holds only the earlier acknowledged rows, `PRAGMA integrity_check` returns `ok`, and a restart on the same database serves normally. A write acknowledged before the kill is present after the restart.

The stock client never retries, so no write is applied twice. To test the harder case, a test proxy forwards one write, lets it commit, kills the worker and drops the reply. The client then sees the same error although the row exists, and the table holds exactly one copy. A test-only wrapper that retries after restarting produces two copies, and the duplicate checker reports them, which shows the checker can fail. Clients must therefore not blindly retry writes after such an error: the outcome is unknown, and the server has no idempotency key.

Revocation does not cancel a request the worker has already verified. In the test, a token is revoked through the shared revocation file while that member's write waits on the lock; the write completes when the lock is released, and the next request with the same token is refused with "authentication failed". The lost reply is simulated by the proxy, while the kill is a real SIGKILL.

A held write lock no longer stops the pool at start-up. Opening a store used
to run its schema setup inside `BEGIN IMMEDIATE` every time, so a worker that
started while another process held the write lock for more than the 5 second
busy timeout exited with "database is locked" and the supervisor stopped the
pool. Now a store whose schema is current opens without the write lock.
`tests/test_worker_boot_lock.py` holds the lock for 7 seconds while a
two-worker pool starts, and the pool serves afterwards. A worker still waits,
and can fail, when the database is new, has an older schema version, or has
owed pad deletions to finish, since those need a write
(`tests/test_store_open_lock.py`).
