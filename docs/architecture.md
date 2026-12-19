# ScopeSpool architecture

How the code is organised, what it stores, and what happens on each read and
write. Rules and their rationale are in the guide pages
([links and retrieval](guide/links_and_retrieval.md),
[channels and viewers](guide/channels_and_viewers.md),
[evaluation](guide/evaluation.md)) and, for the multi-user design, in the
[design document](multi_user_memory_review.md). This
page describes the system as built at schema version 9.

## Contents

1. [Overview](#overview)
2. [Repository layout](#repository-layout)
3. [Components](#components)
4. [Data model](#data-model)
5. [Write paths](#write-paths)
6. [Read path](#read-path)
7. [Audience and claim resolution](#audience-and-claim-resolution)
8. [Pruning](#pruning)
9. [Embeddings](#embeddings)
10. [Evaluation and experiments](#evaluation-and-experiments)
11. [Tests](#tests)
12. [Invariants worth knowing](#invariants-worth-knowing)
13. [What is not built](#what-is-not-built)

## Overview

ScopeSpool is implemented in the `dynmemory` Python module and has no runtime dependencies. Its
core is `MemoryStore`, a class over one SQLite file. Everything else either
calls the store (the CLI, the readers and writers bound to a person, the
evaluation harness, the experiments) or supplies it with vectors (the
embedders).

The store holds typed memories, links between them, optional embeddings, and,
for shared use, channels, members, admins, delegations and source messages.
The store itself is a library: it runs no background process and calls no
language model, so every decision about visibility, replacement and deletion
is deterministic code. An optional local server (`serve`) puts it behind an
authenticated Unix socket.

## Repository layout

```
src/dynmemory/
  store.py        MemoryStore, the data classes, AudienceReader, ChannelWriter,
                  schema and migrations, search, pruning
  embeddings.py   Embedder protocol, NGramHashEmbedder, SentenceTransformerEmbedder
  cli.py          the `memvane` command: memories, links, search, channels,
                  admins, delegation, messages, disputes, who-knows, stale
                  queue and rebuild, tokens, serve, eval
  consolidation.py  Consolidator protocol, ExtractiveConsolidator (rebuilds)
  detection.py    claim equivalence and update-detection interfaces, baselines
  auth.py         TokenAuthority (signed member tokens), sessions
  server.py       ScopeSpoolServer and ScopeSpoolClient over a Unix socket;
                  ProcessScopeSpoolServer (spawned worker processes)
  evaluation.py   labelled evaluation sets, retrieval and pruning reports,
                  negative controls
  longmemeval.py  converts LongMemEval questions into evaluation sets
  longmemeval_v3.py  version 3 conversion: required evidence and supersession
                  as two annotations
  evermembench.py   EverMemBench-Dynamic loader (multi-group histories)
  socialmembench.py SocialMemBench loader with a standard-library Parquet reader
  __init__.py     public exports
eval/             evaluation sets and the LongMemEval label files
experiments/      one script per experiment, and results/ (reports and JSON)
tests/            unittest suites, one per area
docs/             design document, label review, name review, this page
data/             downloaded benchmark data (not tracked; see docs/guide/evaluation.md)
pyproject.toml    package `memvane`, console script `memvane`, optional
                  `embeddings` extra
```

## Components

```mermaid
flowchart LR
  CLI["cli.py<br/>memvane command"] --> Store
  App["Application code"] --> Reader["AudienceReader"]
  App --> Writer["ChannelWriter"]
  Reader --> Store
  Writer --> Store
  Store["MemoryStore<br/>store.py"] --> DB[("SQLite file")]
  Store --> Emb["Embedder<br/>embeddings.py"]
  Eval["evaluation.py"] --> Store
  LME["longmemeval.py"] --> Eval
  Exp["experiments/"] --> Store
  Exp --> Eval
```

- **MemoryStore** owns the database. Each call opens its own connection and
  runs in one transaction. Writes use `BEGIN IMMEDIATE`, so two writers cannot
  read the same state and then both act on it. Foreign keys are on. The path
  `:memory:` gives a private shared-cache in-memory database.
- **AudienceReader** (`store.for_viewers(...)`) is a read-only wrapper bound to
  a fixed, non-empty set of viewers. It passes them to `search`, `get_memory`,
  `get_message`, `sources_of`, `history` and `list_memories`, and has no write
  methods.
- **ChannelWriter** (`store.for_writer(member_id)`) binds the speaker to an
  identity the caller has authenticated. It writes messages and keyed claims,
  retracts that member's messages, and checks channel membership inside the
  write transaction.
- **Guards.** `require_viewers=True` makes the store's own read methods refuse
  an omitted audience, and `require_writer=True` makes `add_memory` and
  `add_message` refuse direct calls. Both are settings of one store instance,
  not of the database file. `secure_delete` (default on) is another per-store
  setting: it makes SQLite overwrite deleted and replaced bytes.
- **Embedders** turn text into vectors. The store treats them as a protocol: a
  `name`, a `min_similarity`, and a call that maps texts to vectors.
- **evaluation.py** builds a store from a labelled set, runs queries, and
  reports recall, reciprocal rank and the rate at which an outdated memory is
  ranked first, next to negative controls.
- **CLI** is an administrative tool. It exposes channels, viewers (`--viewers`),
  member writes (`--as`), messages, disputes, who-knows and rebuilding, but it
  authenticates nobody.
- **auth.py** issues and verifies HMAC-signed member tokens that expire and can
  be revoked, and opens sessions (a reader and a writer bound to the verified
  member).
- **server.py** runs the store in its own process behind a Unix socket with
  owner-only permissions. Each request carries a token; reads run as the
  verified audience, writes as the verified member, and administrative calls
  are not exposed. This is the process-isolation boundary. Malformed requests
  get an error reply rather than an internal error or a dropped thread: text
  arguments must be strings without NUL characters, deeply nested JSON is
  refused as invalid, and a client that hangs up or resets is let go.
- **ProcessScopeSpoolServer** (`serve --workers N --revocations FILE`) runs
  spawned worker processes that accept from one owner-only socket, each with its
  own store connections, and checks revocation in a shared SQLite file. It needs
  a file-backed store with no embedder or an exact `NGramHashEmbedder`. See
  [process workers](process_workers.md).
- **consolidation.py** defines what a rebuild may see: a stale memory and its
  remaining sources, nothing else. **detection.py** defines pluggable claim
  equivalence and update detection.

## Data model

Schema version 9, stored in SQLite's `user_version`. Opening an older database
upgrades it in place. Opening a database whose schema is already current takes
no write lock: the store checks the version and every expected table, index
and column first, and runs the setup under `BEGIN IMMEDIATE` only when
something is missing or owed pad deletions need finishing.

| Table | Holds | Notes |
| --- | --- | --- |
| `memories` | one row per memory | See the columns below. |
| `relationships` | directed links `source relation target` | Relations: `related_to`, `supports`, `contradicts`, `supersedes`, `depends_on`. Primary key (source, target, relation); no self links. |
| `embeddings` | one vector per memory and model | Stored as unit-length float32 bytes. An empty blob records that the text has no usable vector, so it is not embedded again. |
| `channel_members` | one row per stay | `left_at` is null while the member is in. Leaving closes the row; rejoining adds one. |
| `admins` | workspace-wide admins | One list for the whole store. |
| `delegations` | grants of one team key to one member | Timestamped grant and revocation, kept as history. |
| `messages` | immutable attributed source messages | Retraction replaces the content with a tombstone. |
| `memory_sources` | which messages a memory was derived from | Complete list, supplied by the caller. |
| `acknowledgements` | who replied to or reacted to a message | The evidence for "knows"; presence is never recorded as knowing. |
| `viewer_access` | private count and last access per reader and memory | Used by the reader's personal retention list. |
| `keys.pads` (separate file) | one-time pads, only with `key_path` | One pad per memory text, message text and vector. Destroying a pad makes earlier copies of that row unreadable. |

Columns of `memories` that matter most:

| Column | Meaning |
| --- | --- |
| `kind` | one of seven types: `user_preference`, `strategic_insight`, `technical_constraint`, `correction`, `task`, `fact`, `episode` |
| `memory_key` | optional name of a fact; writing the key again revises it |
| `confidence`, `importance` | 0 to 1, used by pruning |
| `access_count`, `last_accessed_at` | updated by searches that record access; used by pruning |
| `archived_at` | set by pruning, by replacement of an unchannelled memory, or by retraction |
| `pruned_at` | marks an archive created by shared pruning; cleared by restore or retraction |
| `superseded_by` | the memory that replaced this one (unchannelled memories) |
| `channel`, `speaker` | where it was said and by whom; both empty for single-user memories |
| `asserted_as_admin`, `asserted_as_delegate` | the speaker's authority, fixed when written |
| `fact_subject` | the person a personal fact is about; empty for team facts |
| `stale_at`, `has_sources` | set when a source message is retracted; whether `memory_sources` rows exist |

Indexes keep one active memory per key among memories without a channel.
Channel keys have no uniqueness constraint: every claim written for a channel
key stays in the table, and reads decide which of them stand.

## Write paths

**Single-user memory (no channel).** `add_memory` stores the memory. If it has
a key, any active memory with that key is archived and marked superseded by the
new one, and its links are handled according to the store's `LinkCarryover`
setting (`keep`, `copy` or `topic`).

**Channel claims.** A keyed claim in a channel needs a speaker and is stored
as written. Nothing is archived or superseded at write time. The write only
records the speaker's authority and checks three things: a key keeps one scope
and personal subject, a speaker whose delegation has lapsed cannot revise their
own delegated claim, and any source messages exist and are available to the
writer. For a bound writer, the first two checks read only claims that writer
can see; trusted calls through the store see every claim that is not stale.

**Messages and sources.** `add_message` records an immutable message in a
channel. A memory may list message IDs as its sources. The writer must
currently belong to every source channel.

**Retraction.** `retract_message` (by the speaker, or by an admin) replaces
the message content with a tombstone, marks every memory listing it as stale and
archived, replaces their text with `[retracted]`, and deletes their embeddings.
The rows keep their ID, key, channel and speaker. Stale memories are withheld
from every ordinary read, and `restore` refuses them. `stale_memories()` is the
queue for trusted code to rebuild them from the sources that remain.

**Links.** `relate(source, target, relation)` needs both memories to exist and
not be archived. A `supersedes` link must stay inside one channel; within a
channel, the source needs the same speaker or higher authority, and the target
cannot be a keyed claim (write a new claim for the key instead). For channel
memories the link is stored and applied at read time; without a channel the
target is archived at once.

**Membership and authority.** `join_channel`, `leave_channel`, `add_admin`,
`grant_delegation` and `revoke_delegation` are trusted store calls. Leaving a
channel also revokes that member's delegations there.

**Acknowledgements.** `writer.acknowledge(message_id, kind)` records a reply or
reaction by a member who can currently read the message.

**Rebuilds.** `rebuild_stale(consolidator)` writes a new memory for each queued
stale memory that has an unretracted source left, from exactly those sources.
It keeps the stale memory's kind, key, channel, speaker, subject, write-time
authority and write time, and supersedes it.

**Encryption.** With `key_path`, each write seals the text (and vector) with a
fresh pad of random bytes in the key file, and each read opens it. Retraction
deletes the pads of the message and its dependent memories.

When the key file is in WAL mode, a write commits its pads first ("pad
first"). It takes the main write lock with a statement that changes nothing,
so the key file stays unlocked. It then commits the new pads to the key file
over a second connection, and only after that commits the sealed rows. A kill
leaves the write absent or complete, never a row without its pad. A kill
between the two commits leaves an orphan pad: random bytes that no row uses.
Message and memory pad ids are fresh uuids. An embedding whose row and pad
already exist is never sealed again, so committing a pad first never replaces
one that a committed row needs. With a rollback-journal key file the write
stays one transaction, which is atomic across both files.

## Read path

`search(query, kind=None, limit=10, viewers=None)` works in this order:

1. **Resolve the audience.** `viewers` becomes a sorted set of member IDs. With
   `require_viewers=True` an omitted audience is an error.
2. **Resolve claims.** `_claim_view` replays the channel claims the audience may
   use (see the next section), giving each memory's replacement, its
   `claim_status`, and the contradiction links between claims of one key.
3. **Build the candidate set.** Active memories that are visible, not replaced
   in this view, and match the `kind` filter. Everything below sees only this
   set, so a hidden memory changes no score.
4. **Embed missing text.** With an embedder, only visible memories without a
   vector are embedded, so hidden text never reaches the embedder.
5. **Score lexically.** A BM25-style score over the memory text and key, with
   document frequencies computed over the candidate set. It also reports
   `coverage`, the share of the query's inverse-document-frequency mass that a
   memory contains.
6. **Score by vector.** Cosine similarity against stored vectors, counted only
   at or above the embedder's `min_similarity`.
7. **Fuse.** With an embedder, the lexical and vector rankings are combined by
   reciprocal rank fusion (constant 60). Without one, the lexical scores are
   used. Direct scores are scaled so the best is 1.
8. **Add the graph hop.** Neighbours of the matches gain a score from the
   relation weight (`related_to` 0.45, `supports` 0.5, `contradicts` 0.6,
   `supersedes` 0.55, `depends_on` 0.45). A direct match's score becomes
   `min(1.35, seed + 0.35 * graph)`; a memory reached only by a link scores
   `0.65 * graph`.
9. **Attach links.** Each result lists its links to other results and every
   `contradicts` link to an active, visible memory, even one cut off by `limit`
   or the `kind` filter. Under `topic` carry-over a link to an earlier version
   of a fact counts as a link to its current version.
10. **Return** `SearchResult` rows with the score, how it matched, the raw
    signals (`lexical_score`, `vector_score`, `coverage`), the links and the
    `claim_status`. If access is recorded, the shown memories' access counts
    are updated in the same transaction.

`get_memory`, `history` and `list_memories` apply the same visibility rule and
the same claim view, so `superseded_by` and `archived_at` reflect only the
replacements that audience can see.

`disputes(viewers)` replays each visible channel key and returns a table of
every speaker's latest claim with its status, for keys whose values differed.
`who_knows(memory_id, viewers)` reports stated, acknowledged and had-access
members, using only visible claims and visible source messages. Claim
comparison uses exact text unless the store was given a `claim_equivalence`.

## Audience and claim resolution

**Visibility.** A memory is visible to a set of viewers if it has a channel,
every viewer is a current member of that channel, and every viewer is also a
current member of the channel of each source message it lists. A stale memory
is never visible. A memory without a channel is hidden from every viewer.
Membership is read at each call, so joining and leaving take effect at the next
read.

**Resolution.** For one channel key, a read takes the visible, non-stale claims
in the order written and replays rule 2:

- a claim replaces its own speaker's earlier claims;
- a claim with authority (an admin, a delegate of that key, or the subject of
  a personal fact) also replaces every claim of equal or lower rank, if it
  outranks all other standing claims, or ties them while restating its own
  standing claim;
- a standing claim with different text from the new claim is linked to it as a
  `contradicts` link.

Standing claims are labelled `current`, `disputed`, `agrees` or `overruled`.
Text is compared after trimming and case folding; there is no semantic
conflict detection. A stored `supersedes` link between channel memories also
counts, but only while its source memory is visible and not stale.

Because resolution happens at read time over what the audience can see, a write
the audience cannot see replaces nothing for them, and retracting a claim brings
back whatever it had replaced. The experiments in
[audience_noninterference.py](../experiments/audience_noninterference.py),
[audience_write_outcomes.py](../experiments/audience_write_outcomes.py) and
the others listed below test this.
[longmemeval_shared_workspace.py](../experiments/longmemeval_shared_workspace.py)
repeats the visibility checks on real LongMemEval text.
[longmemeval_retraction.py](../experiments/longmemeval_retraction.py) does the same
for retraction and rebuild.

## Pruning

`prune` archives memories whose retention score falls below a threshold. The
score is `importance * confidence * exp(-idle_days / decay_days) *
(1 + 0.25 * log1p(access_count))`. A memory is only considered once it is older
than `min_age_days`, memories at or above `protect_importance` are never
pruned, and `decay_days_by_kind` can override the decay per memory type. The
default is a dry run that returns the candidates. Archived memories stay in the
table and `restore` can reactivate them, unless they were superseded or are
stale. Channel claims already replaced in the global view are skipped.

Prune reads its candidates in a few large values instead of row by row: one
JSON array per (importance, confidence) group for scoring, then one JSON array
of the candidates' rows and one object of their pads. Python's sqlite3 module
releases and retakes the GIL on every row step, so with readers running in
other threads a row-by-row preview spent most of its time waiting for the
GIL. Stores whose SQLite lacks the JSON functions use the row-by-row path.
`prune(details=False)` (CLI `prune --summary`) returns `PruneSummary` items
without reading content.

Private tracking for a single reader can make a pruned memory discoverable
through that reader's personal list for 90 days after access. Shared pruning
uses the shared counts. The personal list applies current channel and source
visibility. See the [private retention contract](per_viewer_retention.md).

## Embeddings

Both backends run locally, so memory text never leaves the machine.

- `NGramHashEmbedder`: character n-gram feature hashing (512 dimensions,
  3-grams, default `min_similarity` 0.25). No dependencies; it matches
  surface-form overlap, not meaning.
- `SentenceTransformerEmbedder`: a local sentence-transformers model (default
  `min_similarity` 0.3), available through the optional `embeddings` extra.

The store keeps one vector per (memory, embedder name), so changing embedder
adds vectors rather than replacing them.

## Evaluation and experiments

**Harness.** `evaluation.py` loads a labelled set (`eval/synthetic_set.json`
shows the format) or a suite of sets, builds a store for each, and reports
recall, mean reciprocal rank and the stale-first rate for several
configurations. Each mechanism is compared with the configuration without it
and with a negative control built to carry no signal: links moved to the wrong
memories (`wrong_links`) and vectors assigned to the wrong memories
(`PermutedEmbedder`). `memvane eval` runs it. `longmemeval.py` converts
LongMemEval questions into such sets, using the label files in `eval/`.

**Experiments.** Each script in `experiments/` fixes its decision rule in its
docstring before it is run, includes positive and negative controls, and writes
a Markdown and JSON report to `experiments/results/`.

| Script | Question |
| --- | --- |
| `longmemeval_knowledge_update.py` | Should links carry over to a fact's new version? |
| `longmemeval_silence.py` | Can a score gate tell when there is no answer? |
| `audience_access_channel.py` | Does a read leave a trace (access counters, prune) that another member can see? |
| `longmemeval_detector_baselines.py` | Do the shipped update detectors find which fact a new message replaces? (provisional) |
| `longmemeval_v3.py` | Do updates help or hurt once required evidence is scored in full? (provisional) |
| `longmemeval_update_detection.py` | Can a small local model find updates itself? (The recorded run failed its validity check and is archived.) |
| `audience_side_channel.py` | Can a viewer detect words in memories they cannot see through scores? |
| `audience_link_paths.py` | Do links (graph hop, contradiction flags, topic carry-over) reveal hidden memories? |
| `audience_utility.py` | Does filtering before retrieval cost a viewer answers? (`--hard`: a workload below the ceiling, with planted ranking faults) |
| `audience_noninterference.py` | Does anything hidden change what viewers read, including after retractions? |
| `audience_write_outcomes.py` | Does a bound writer's write outcome depend on claims it cannot see? |
| `audience_retraction_canary.py` | Does retraction erase the text, rebuild correctly, and leave earlier encrypted copies unreadable? |
| `audience_disputes_who_knows.py` | Do hidden claims or acknowledgements change dispute tables or who-knows answers? |
| `longmemeval_cross_user_disputes.py` | The same on real LongMemEval update turns: is the dispute shown, and do hidden claims change it? |
| `private_retention_verification.py` | Does private tracking leave shared pruning and observers unchanged while keeping a personal list? |
| `private_retention_scale.py` | Does private retention hold, without lock errors, at 256 to 4,096 memories and 2 to 8 readers? |
| `private_retention_socket.py` | The same end to end through the authenticated socket server |
| `evermembench_control.py` | Does the EverMemBench loader key every evidence reference correctly (canary control)? |
| `evermembench_audience.py` | Do group boundaries hold on EverMemBench's multi-group histories (FULL vs VISIBLE noninterference, with a power control and a leak fault)? |
| `evermembench_retrieval.py` | Do hybrid search and links change cited-evidence retrieval on EverMemBench? Approved runs: n-gram hybrid (rule dated 2026-11-26) and MiniLM hybrid (2026-12-18); see [EverMemBench](evermembench.md#retrieval-experiment). |
| `socialmembench_control.py` | Does the SocialMemBench loader key every evidence anchor to the right turn (canary control)? |
| `socialmembench_departed.py` | Does a departed member lose access to the turns cited by the departed-member questions? |
| `socialmembench_retrieval.py` | Do within-session links change question-text retrieval (approved rule, one recorded run)? |
| `private_retention_socket_processes.py` | Does a multi-process socket server keep responses and personal counts identical? |
| `profile_concurrent_search.py` | Where does concurrent search time go in one process? |
| `physical_erasure.py` | Do retracted bytes remain in the database, WAL or journal files? |
| `store_equivalence_synthetic.py`, `store_equivalence_holdout_run.py`, `store_equivalence_robust.py` | Exploratory: can a candidate store-level equivalence rule be checked on synthetic and held-out cases? |
| `longmemeval_agent_consensus_eval.py`, `longmemeval_export_consensus.py`, `longmemeval_round2_consensus.py`, `consensus_audit_round2.py`, `consensus_normalization_apply.py`, `readiness_audit_round2.py` | Exploratory AI-agent pilot tooling: summarise and audit AI-agent ballots on update labels. These are not human review or labels. |

Results from single-user LongMemEval runs are marked provisional until the
[label review](longmemeval_label_review.md) findings are resolved.

## Tests

Standard-library `unittest`; no test dependencies. From the project root:

```
PYTHONPATH=src python3 -m unittest discover -s tests
```

| Area | Files |
| --- | --- |
| Store, CLI, embeddings, links | `test_store.py`, `test_cli.py`, `test_embeddings.py`, `test_link_carryover.py`, `test_lean_scan.py`, `test_store_speedups.py`, `test_prune_details.py`, `test_reference_guard.py` |
| Private retention and read transactions | `test_per_viewer_retention.py`, `test_private_retention_races.py`, `test_shared_access_transactions.py`, `test_private_retention_scale.py`, `test_private_retention_socket.py` |
| EverMemBench loader, control, audience test and retrieval | `test_evermembench.py`, `test_evermembench_audience.py`, `test_evermembench_retrieval.py` |
| SocialMemBench loader and control | `test_socialmembench.py` |
| Process workers, n-gram embedder in workers, worker death, shared revocation, large keyed pruning | `test_process_server.py`, `test_process_server_ngram.py`, `test_worker_death.py`, `test_worker_boot_lock.py`, `test_client_errors.py`, `test_serve_sigterm.py`, `test_revocation_hardening.py`, `test_prune_large_keyed.py` |
| Erasure, crash consistency and store opening | `test_wal_checkpoint.py`, `test_crash_consistency.py`, `test_pending_pad_deletions.py`, `test_store_open_lock.py`, `test_crash_keyed_writes.py`, `test_pad_first_writes.py` |
| Store-equivalence experiments (exploratory) | `test_store_equivalence_synthetic.py`, `test_store_equivalence_holdout.py`, `test_store_equivalence_robust.py` |
| AI-agent consensus pilot tooling (exploratory; not human labels; frozen 2026-12-19) | `test_longmemeval_agent_consensus_eval.py`, `test_longmemeval_export_consensus.py`, `test_longmemeval_adjudicate_ballots.py`, `test_longmemeval_adjudicate_paraphrases.py`, `test_longmemeval_agent_reworded_disputes.py`, `test_consensus_normalization_apply.py`, `test_readiness_audit_round2.py`, `test_reproduce_followup.py` |
| Review packet re-blinding (tooling; running it for reviewers is the owner's job) | `test_reblind_review_packets.py` |
| Evaluation harness and conversion | `test_eval.py`, `test_longmemeval.py`, `test_longmemeval_v3.py`, `test_longmemeval_v3_experiment.py`, `test_longmemeval_detector_baselines.py`, `test_experiment_statistics.py`, `test_update_detection.py` |
| LongMemEval experiments on real text (shared workspaces, retraction, reworded store, history retrieval) | `test_longmemeval_shared_workspace.py`, `test_longmemeval_retraction.py`, `test_longmemeval_reworded_store.py`, `test_longmemeval_history_retrieval.py` |
| Channels, viewers, writers, sources | `test_audience.py`, `test_claim_resolution.py` |
| Disputes, who-knows, encryption, rebuild | `test_disputes_who_knows.py`, `test_encryption_and_rebuild.py` |
| Tokens, sessions, the server, detection | `test_auth_server.py`, `test_server_faults.py`, `test_detection.py` |
| The audience experiments | `test_audience_side_channel.py`, `test_audience_link_paths.py`, `test_audience_utility.py`, `test_audience_noninterference.py`, `test_audience_write_outcomes.py`, `test_audience_retraction_canary.py`, `test_audience_disputes_who_knows.py`, `test_audience_access_channel.py`, `test_longmemeval_cross_user_disputes.py` |

`test_lean_scan.py`, `test_store_speedups.py` and `test_prune_details.py` compare
the store with older commits read from git history and skip when those commits
are missing (a shallow clone or an exported tree). `test_reference_guard.py`
fails when `CI=true` and a reference commit is missing, so CI cannot silently
skip them; outside CI it skips. CI checks out full history (`fetch-depth: 0`).
A new reference-commit test module must be added to the guard's `MODULES`.

The experiment tests check each script's own machinery, including that an
injected fault is detected, so a passing experiment means something.

## Invariants worth knowing

- A search with `viewers` behaves as if the store held only what those viewers
  can see: ranking statistics, graph neighbours, contradiction flags, topic
  carry-over and embedding all use the visible set.
- Channel memories are never archived or superseded by a write; unchannelled
  memories keep write-time replacement.
- A bound writer's write outcome does not depend on claims the writer cannot
  see.
- Retraction hides a memory from every ordinary read and keeps whatever it
  replaced standing.
- The store object authenticates no one: whoever holds it chooses identities.
  Untrusted callers go through tokens and the server, which owns the SQLite
  file and the key file.
- Disputes and who-knows answers are computed from what the viewers can see.

## What is not built

- A model-based consolidator. `rebuild_stale` accepts one, but the project
  ships only the extractive baseline and calls no model.
- A validated update detector or semantic equivalence. The interfaces and
  baselines exist; measuring them on LongMemEval waits for the human review of
  the knowledge-update labels.
- Erasure from backups of the key file, from rollback journals, WAL files and
  the filesystem's own remnants. With `key_path`, earlier copies of the main
  database cannot be read for retracted rows. With `secure_delete`, the main
  file keeps no deleted bytes in the checked experiments, while a
  [physical-file scan](../experiments/results/physical_erasure.md) found the
  old plaintext in a live WAL until a truncate checkpoint;
  `checkpoint_after_retraction=True` (off by default) runs that checkpoint after
  each retraction, best effort.
- Atomic pad destruction in the retraction commit itself. Since schema
  version 9 a retraction's commit writes only the main database: it replaces
  the texts and records the owed pad ids in `pending_pad_deletions`. The pads
  are deleted from the key file in a second commit, and the records are removed
  in a third. Every store open and every outermost write transaction finishes
  owed deletions first. Until then, after a crash, the pads stay in the key
  file. If the pad step fails (for example, the database stays locked),
  `retract_message` raises although the retraction itself committed.
  `tests/test_crash_consistency.py` checks every kill point and racy kills
  during COMMIT in both journal modes after a reopen, and a fault control that
  skips recovery leaves torn states.
- Two gaps remain in crash atomicity of keyed writes. Pad first (see Write
  paths) fixed the main WAL case. Before it, a kill during the COMMIT of
  `add_memory`, `add_message` or the embedding pass left the row without its
  pad in 55% to 77% of racy kills. With pad first,
  `tests/test_crash_keyed_writes.py` found no row without its pad. Its fault
  control restores the single transaction (the test-only
  `MemoryStore.single_transaction_writes`) and tears again in 30% to 75% of
  racy kills. The two remaining gaps:
  - Orphan pads are never reclaimed. Each kill between the two commits leaves
    one, so the key file grows slightly.
  - If the main file is in WAL mode but the key file uses a rollback journal,
    writes stay one transaction and can still tear.
- Persistence of a pad commit across power loss, as distinct from a process
  kill, is untested. The kill tests do not cover it.
- Authentication for the CLI, which stays an administrative tool. Persistent
  token revocation is built: with `revocation_path` (`serve --revocations`) the
  authority checks a shared SQLite table on every request, and the trusted
  `revoke-token` command writes to it. Without that option, revocation stays
  in the authority instance. See [process workers](process_workers.md).
- Semantic conflict detection across different keys.
