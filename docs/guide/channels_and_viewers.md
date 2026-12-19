# Channels and viewers

Back to the [README](../../README.md). This page covers channels, viewers, retraction, disputes, encryption at rest, the local server, and the command line.

## Channels and viewers

The Python API supports shared memory for several people. The trusted local
CLI also provides channel management through `channel` and scoped reads
through `--viewers`.

```python
from dynmemory import MemoryStore

store = MemoryStore("./shared.sqlite3", require_viewers=True, require_writer=True)
store.join_channel("design", "alice")
store.join_channel("design", "bob")
store.join_channel("board", "dana")

store.for_writer("alice").add_memory("The launch is on Friday.", "fact", channel="design")
store.for_writer("dana").add_memory("The launch may be cancelled.", "fact", channel="board")

bob = store.for_viewers("bob")
bob.search("launch")                          # the design memory only
store.for_viewers(["bob", "dana"]).search("launch")  # nothing: no shared channel
store.search("launch")                        # raises: viewers are required
store.add_memory("x", "fact")                  # raises: bound writer required
```

- **Who sees what.** `viewers` names the people who will see the answer. A
  memory is visible if every viewer is a current member of its channel.
  `for_viewers` binds an audience to `search`, `get_memory`, `history` and
  `list_memories`. Obtain viewer identities from a trusted source and give
  the bound reader to code serving those people. The store also accepts a
  `viewers` argument directly on each of these methods.
- **Guard user-facing reads.** `require_viewers=True` makes those four store
  methods raise if the audience is omitted. The setting belongs to the store
  instance, not the database file. The CLI opens an unguarded store and is an
  administrative tool for someone who can access the SQLite file.
- **Guard member writes.** `for_writer(member_id)` binds the `speaker` to a
  trusted identity and checks current channel membership inside the write
  transaction. `require_writer=True` rejects direct `add_memory` calls on that
  store instance. Give the bound writer to user-facing code; keep the store
  itself with trusted administrative code. Authentication and protecting the
  SQLite file remain the application's responsibility.
- **Membership is checked when reading.** Someone who joins a channel can read
  everything already in it. Someone who leaves (`leave_channel`) loses it at
  the next read, including what they said themselves.
- **Hidden memories are left out before embedding and ranking.** They change
  no score, add no linked neighbour and appear in no link, including
  `contradicts` links and links carried over between versions.
- **A memory without a channel is hidden from every viewer.** Memories written
  before channels existed have none.
- **Keys belong to a channel.** The same key in two channels names two
  separate memories, and a memory can only supersede one in its own channel.
  A write in one channel therefore never replaces a memory in another.
- **Claims are resolved when read.** A channel memory is never archived or
  superseded when another is written. Each read works out which claims
  replace which, their `claim_status`, the `contradicts` links between claims
  of one key, and `superseded_by` and `history`, from the memories that read
  may use: visible to its viewers and not stale. A claim drawn from a source
  some viewers cannot see therefore replaces nothing for them, and a retracted
  claim no longer replaces anything. An explicit `supersedes` link between
  channel memories is applied the same way, and cannot target a keyed claim
  (write a new claim for the key instead). `relate` checks only that its two
  memories exist and are not archived (pruned or stale); it can link a claim
  that some viewers see as replaced, and the link counts for viewers in whose
  view that claim still stands.
- **Speaker claims remain attributed.** A keyed channel memory needs a
  `speaker`. That speaker can correct their earlier claim. A different
  speaker's differing claim remains active with a `contradicts` link. Search
  returns both with `claim_status="disputed"`. Text comparison ignores case
  and surrounding whitespace; it does not detect semantic equivalence.
- **Admin resolution.** A trusted caller can register a workspace admin with
  `store.add_admin("dana")`. An admin's keyed channel write replaces
  non-admin claims and closes their dispute. A later non-admin disagreement is
  shown as `claim_status="overruled"` while the admin claim stays `"current"`.
  Two admins' first differing claims remain disputed until one restates.
  Admin authority is recorded on each claim when it is written, so appointing
  someone later does not promote their earlier statements. Resolved claims
  remain available through `history`.
- **Personal facts.** Pass `fact_subject="carol"` with a channel and key for a
  claim about Carol. Carol's own correction supersedes other reports, including
  an admin's. An admin's report about Carol does not gain team-fact authority.
  A key keeps one scope and personal subject throughout its history; choose
  separate keys when two people have the same attribute.
- **Delegation.** A trusted store caller can grant one team key in one channel:
  `store.grant_delegation("design", "review", "alice", granted_by="dana")`.
  The grantor must be a workspace admin and Alice a current channel member.
  Alice's next write to that key can resolve ordinary disagreement, while an
  admin still outranks it. `revoke_delegation(..., revoked_by="dana")` ends the
  grant; leaving the channel also ends it. Claims retain the authority they
  had when written. A former delegate cannot replace their own still-active
  delegated claim with an ordinary write. Grant and revocation events remain
  in the database.

Limits:

- A store opened without `require_viewers=True` still permits unrestricted
  reads for single-user and administrative use. Applications must keep that
  store and the database file away from untrusted callers.
- The store itself does not authenticate identities. `add_admin`, membership
  changes, direct administrative writes, and the SQLite file require trusted
  code. For untrusted callers, use signed tokens and the local server
  (see [Authentication and the local server](#authentication-and-the-local-server)).
- Access counts and pruning are shared by everyone in the store.
- A bound writer's writes are judged only on the claims that writer can see:
  the refusal of a change of a key's scope or personal subject, and of a
  lapsed authority revising its own claim, cannot reveal a hidden claim.
  Trusted calls through the store itself still check every claim. A key can
  therefore hold claims of different scope when some are hidden from the
  writer; reads resolve each claim by its own authority.
- Disagreements are shown as tables by `disputes()`, worked out at read time
  rather than stored. Stale derivations are rebuilt by `rebuild_stale()` with a
  consolidator you supply; the store calls no model itself. The broader design
  is in [docs/multi_user_memory_review.md](../multi_user_memory_review.md).

### Source messages and retraction

Use source messages when a claim or summary is derived from human text:

```python
writer = store.for_writer("alice")
message = writer.add_message("The launch moved to Monday.", channel="design")
claim = writer.add_memory(
    "The launch is Monday.", "fact", channel="design", memory_key="launch",
    source_message_ids=[message.id],
)
store.for_viewers("bob").sources_of(claim.id)  # the attributed source message
writer.retract_message(message.id)
store.stale_memories()                           # trusted rebuild queue
```

A derived memory is readable only by current members of its own channel **and
every source message's channel**. A writer must currently belong to each source
channel. Retraction replaces the message content with a tombstone, marks every
memory listing it as a source stale, archives those memories, replaces their
text with `[retracted]` (the row keeps its ID, key, channel and speaker, so a
rebuild knows what to redo), and removes their embeddings. Search, history, direct reads and link traversal exclude stale
memories, and whatever a stale memory had replaced stands again at the next
read: retracting a correction brings back the earlier claim, and retracting an
admin's resolution reopens the dispute. `restore` cannot reactivate a stale
memory. Rebuild by recomputing its content
and adding a new memory with only valid source message IDs; the store cannot
regenerate model-written text itself. Trusted code can inspect the old source
list with `sources_of(memory_id, include_stale=True)`.

Existing memories without `source_message_ids` retain their previous behavior
and cannot be invalidated through message retraction. Source messages are
retrievable by ID, but are not yet indexed by text search. No live row keeps the
retracted text, and with `secure_delete` (the default, `secure_delete=False` to
turn it off) SQLite overwrites the bytes of deleted and replaced rows: in the
retraction experiment the raw database file held a retracted word in 0 of 500
trials, against 495 of 500 without it. Copies of the file made earlier,
backups, rollback journals, WAL files and the filesystem's own remnants are not covered. A
[physical-file scan](../../experiments/results/physical_erasure.md) found a retracted
plaintext canary in the live WAL until a truncate checkpoint.
`MemoryStore(..., checkpoint_after_retraction=True)` runs that checkpoint after
each retraction (off by default). It is best effort: if another connection holds
the WAL the checkpoint is skipped or partial, the retraction still succeeds, and
`store.last_checkpoint` says so. With the option on, the scan found the canary in
no scanned file ([report](../../experiments/results/physical_erasure_checkpoint.md)). When
deriving from another memory, the caller must carry forward its complete raw
source-message list and preserve the parent's channel restrictions; the store
does not track parent-memory dependencies or verify that source text supports
the derived claim.

Why leave hidden memories out before ranking instead of dropping them from the
results? Because the scores of the memories a viewer can see depend on the
ones they cannot. `experiments/audience_side_channel.py` shows this on
synthetic data (200 trials, lexical search). A viewer who searched for a word
next to a nonsense word could tell, in 200 of 200 trials, that the word
occurred in a channel they were not in, even in a single memory, when hidden
memories were dropped after ranking. With `viewers` the two searches were
identical in 200 of 200 trials, and the probe still fired when the word was in
the viewer's own channel (positive control). The data were written alongside
the code, so this shows the mechanism, not how often it matters in real use.
Results: `experiments/results/audience_side_channel.md`.

A read used to leave a trace: the counters it updates are shared, and in
`experiments/audience_access_channel.py` another member of the channel named the topic of a
reader's query from the memories whose `access_count` changed in 500 of 500 trials, and also
from what a later `prune` kept (first run, kept in `audience_access_channel_run1_superseded/`).
Reads for named viewers are now silent by default; in the second run (500 trials) bob saw
nothing in any trial, nothing changed for members of other channels, and rankings were
unchanged. A reader who opts in with `record_access=True` or `--record` still leaves the trace
(500 of 500), and the server does not let members opt in. Results:
`experiments/results/audience_access_channel.md`.

On real text, `experiments/longmemeval_shared_workspace.py` treats LongMemEval
question histories as shared workspaces (private, shared and team channels,
a joiner and a leaver, canaries, cross-channel links). Over 601 workspaces and
18,177 reads there were no leaks, every ranking matched a reference store built
from the experiment's own visibility record, and no visible item was blocked.
Six injected faults were each caught. Filtering before ranking costs owners
0.010 RR@10 against filtering after (interval -0.017 to -0.004). The access
structure is invented. A blind human spot-check of 40 of the 120 other-user
answer-text hits found no leak (controls valid; see
`experiments/results/spot_check/outcome.md`), but 80 were not reviewed.

Retraction on real text (`experiments/longmemeval_retraction.py`, 200 trials):
after a message is retracted, none of its distinctive words remained in any stored
value or any read, reads matched a store that never got the message (linked and
unlinked, 1,798 of 1,798 queries), rebuild used only the remaining sources and kept
the links to live memories, and a key-file backup recovered nothing. Four injected
faults were each caught. Two flaws in link carry-over were found and fixed along the
way (see the review document). Text copied into a memory that does not list the
message as a source is not found by the store. Results:
`experiments/results/longmemeval_retraction.md`. Results: `experiments/results/longmemeval_shared_workspace.md`.

```bash
python3 -I experiments/audience_side_channel.py
```

### Disputes and who knows what

`disputes(viewers=...)` returns each channel key whose claims have disagreed,
as a table with one row per speaker's latest claim: who, says, when, where and
status (`current`, `disputed`, `agrees` or `overruled`). After an admin's
resolution the table stays available as history: the admin's row is current,
claims that matched it agree and the others are overruled. `open` tells whether
standing claims still disagree.

`who_knows(memory_id, viewers=...)` reports who **stated** the value (the
speaker, and anyone holding a standing claim with the same value), who
**acknowledged** it (replied or reacted to a source message, recorded with
`writer.acknowledge(message_id, "replied")`), and who only **had access**.
Being in the channel never counts as knowing.

Both are computed from what the viewers can see: a hidden claim adds no row,
changes no status and makes nobody a stater. In
`experiments/audience_disputes_who_knows.py` (500 pairs) both answers were
identical with and without hidden claims and acknowledgements, a reply counted
as knowing and presence only as access; with an injected fault that computed
them over every memory, they differed in 496 of 500 pairs.

On real text (`experiments/longmemeval_cross_user_disputes.py`, 470 trials), the older
and newer turns of each LongMemEval knowledge update were stated as claims on one key
by two members, with hidden claims from a channel the readers cannot see. Every audience
saw one open dispute with the real sentences; replies counted as knowing, presence only
as access, and the hidden claims changed nothing (470 of 470 on every rule; the injected
fault was caught in 470 of 470). Two members of equal standing stay disputed whichever
spoke later; only an admin's claim settled it. Speakers are staged and values are
compared as exact text. Results: `experiments/results/longmemeval_cross_user_disputes.md`.

```python
writer = store.for_writer("bob")
writer.acknowledge(message.id, "replied")
store.for_viewers("carol").disputes()
store.for_viewers("carol").who_knows(claim.id)
```

### Rebuilding stale memories

`store.rebuild_stale(consolidator)` takes each memory in the stale queue and
calls `consolidator(stale_memory, remaining_sources)` with only the source
messages that were not retracted. The returned text becomes a new memory that
lists exactly those sources and keeps the original kind, key, channel, speaker,
subject, write-time authority and place in write order, and the stale memory
leaves the queue. `ExtractiveConsolidator` (in `dynmemory.consolidation`)
simply joins the remaining texts; a model-based consolidator can be passed if
it sees nothing beyond the sources it is given. A memory with no remaining
source stays in the queue. In the retraction experiment (500 trials) 684
memories were rebuilt, each from exactly its remaining sources and none with a
retracted word; a consolidator that leaked a retracted word was caught in every
trial that had something to rebuild.

### Encryption at rest

`MemoryStore(path, key_path="memory.keys")` stores every memory's and message's
text, and every vector, encrypted with a one-time pad of random bytes held in a
separate key database. Reads are unchanged. Retraction destroys the pads of the
message and of the memories derived from it, so a copy or backup of the main
database taken before the retraction can no longer be read for that text. A
backup of the key file restores the pads it holds, so keep it separate or do
not back it up. Rows written before encryption was turned on stay readable as
plain text until they are rewritten. Standard library only. In the retraction
experiment no copy made before a retraction yielded retracted text with the key
file (500 of 500 trials); without destroying the pads, every copy did.

In WAL mode a transaction that spans the main database and the attached key
file is atomic for each file but not for both. An earlier crash test killed the
process during a retraction's commit and found the text retracted but the pads
kept in 1 of 12 and 1 of 40 attempts. Since schema version 9 the retraction
commits first, together with a record of the pads it owes, and the pads are
destroyed right afterwards. If the process dies in between, the retracted text
is already gone, and the pads are destroyed the next time the store is opened
or written to; until then they remain in the key file, so keep it private. A
store opened without its key file keeps the record and finishes on the next
keyed open. With recovery,
[`tests/test_crash_consistency.py`](../../tests/test_crash_consistency.py)
found no torn state in either journal mode (40 racy kills per run, three runs
on each Python version tested).

Writes are covered too. When the key file is in WAL mode, each new pad is
committed to the key file just before the row that needs it. A crash then
cannot leave a row without its pad.
[`tests/test_crash_keyed_writes.py`](../../tests/test_crash_keyed_writes.py)
found none; before this change, 55% to 77% of racy kills did. A crash between
the two commits can leave one unused pad, which is harmless and takes a few
bytes. Rollback-journal mode, the default, writes in one transaction and never
tore. One mix is still unprotected: a main database in WAL mode with a key file
in rollback-journal mode. Use the same journal mode for both files.

### Authentication and the local server

`dynmemory.auth.TokenAuthority(secret)` issues tokens signed with HMAC-SHA256
that name a member and expire (`issue(member_id, ttl_seconds=...)`,
`verify(token)`, `revoke(token)`). `open_session(store, token, authority)`
returns a reader and a writer bound to the verified member, so untrusted code
never chooses an identity.

`dynmemory.server.ScopeSpoolServer` serves a store over a Unix socket created with
owner-only permissions. Every request carries a token; reads run as the
verified audience and writes as the verified member, and administrative calls
are not exposed. `ScopeSpoolClient(socket_path, token)` is the matching client.
A connection that sends nothing for `idle_timeout` seconds (default 300) is
closed, so an idle client cannot hold a server thread. A malformed request
gets an error reply: text arguments must be strings without NUL characters,
and invalid or deeply nested JSON is refused.

```bash
scopespool new-secret ./secret                         # 32 random bytes, mode 0600
scopespool --db team.sqlite3 serve --socket ./scopespool.sock --secret-file ./secret
scopespool token alice --secret-file ./secret          # give this token to alice
```

`serve --workers N --revocations ./revoked.db` runs N worker processes on one
socket and checks a shared revocation file on every request. It accepts a
store with no embedder or with `--embedder ngram`, and refuses other embedders;
see [process workers](../process_workers.md). `scopespool revoke-token TOKEN
--secret-file ./secret --revocations ./revoked.db` revokes a token there. It
refuses a revocation file that does not exist (pass `--create` to start one), so
a mistyped path cannot silently drop earlier revocations. If the file goes
missing while the server runs, every request is refused with "internal error".

To stop a local server, press Ctrl-C or send SIGTERM (`kill <pid>`), in either
single-process or worker mode. Both remove the socket file and exit with status
0; SIGTERM also works for a server started as a background job, where Ctrl-C
(SIGINT) is ignored. SIGKILL leaves the socket file behind, and a later `serve`
on the same path refuses to start ("socket path already exists") until you
delete it.

If the server closes the connection without a complete reply (for example, a
worker was killed), the client raises `ServerClosedError`, a `ConnectionError`.
The outcome of that request is unknown, so do not blindly retry a write. A
store whose schema is current opens without SQLite's write lock, so workers can
start while another process is writing; a new or older-version database still
needs the lock. See [process workers](../process_workers.md#worker-failure).

### Equivalence and update detection

By default two claims of one key agree only if their text matches after
trimming and case folding. `MemoryStore(..., claim_equivalence=...)` replaces
that test; `dynmemory.detection.EmbeddingEquivalence(embedder, threshold=0.9)`
treats claims whose embeddings are close enough as agreeing.
`store.detect_update(text, detector, viewers=...)` returns the visible memory a
new text would replace, according to a detector such as
`OverlapUpdateDetector` or `EmbeddingUpdateDetector`; the caller decides what
to do with the answer. On LongMemEval none of them was usable at its
defaults (see [the detector evaluation](evaluation.md#longmemeval-update-detector-baselines)).

### Command line for channels and viewers

The CLI now covers channels, admins, delegation, messages, disputes,
who-knows, the stale queue and rebuilding. `--viewers alice,bob` scopes reads,
`--as alice` writes as a member with membership checks, and `--key-file`
turns on encryption. The CLI still authenticates nobody: anyone who can run it
on the database file can choose those options.

```bash
scopespool --db team.sqlite3 channel join design alice
scopespool --db team.sqlite3 --as alice message add "Review is Thursday" --channel design
scopespool --db team.sqlite3 --viewers carol disputes
scopespool --db team.sqlite3 --viewers carol who-knows MEMORY_ID
```
