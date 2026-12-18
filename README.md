# ScopeSpool

ScopeSpool is a local-first prototype for **self-evolving agent memory**. It
demonstrates typed memory, explicit knowledge links, hybrid retrieval, and
conservative memory pruning in a small Python package backed by SQLite.

## What it does

- Stores memories as typed records: preferences, constraints, corrections,
  tasks, facts, episodes, and strategic insights.
- Keeps versions. Writing a stable key again, or linking a new memory as
  superseding an old one, archives the old version and records the
  replacement. `history` shows every version of a memory.
- Ranks active memories with a BM25-style lexical score, optionally fused with
  vector similarity, then expands results by one explicit relationship hop.
  Each result lists the links that connect it to the other results, and
  always shows when an active memory *contradicts* it.
- Tracks access counts and last-access times so repeated use protects a memory
  from pruning.
- Scores old memories by importance, confidence, inactivity decay (optionally
  per memory type), and access frequency. High-importance memories are
  protected, candidates are previewed before they are archived, and archived
  memories can be restored.
- Measures retrieval and pruning against a labelled evaluation set, next to
  negative controls, and converts the public LongMemEval benchmark into such
  sets to test knowledge updates.
- Lets you choose what happens to a memory's links when a newer version
  replaces it (`--link-carryover keep|copy|topic`).
- Records the channel a memory was said in and who said it, and can search as
  a named set of viewers who see only the channels they all belong to
  (see [Channels and viewers](https://github.com/hfarhidzadeh/scopespool/blob/main/docs/guide/channels_and_viewers.md#channels-and-viewers)).
- Keeps all data in a local SQLite file. There are no runtime dependencies;
  the optional semantic embedding backend also runs locally.

This is a research prototype, not a production multi-agent or LLM platform. It
does not call an LLM or extract entities automatically, and links are written
explicitly. Pruning archives records rather than permanently deleting them.

For how the code is organised, what the database holds and what each read and
write does, see [docs/architecture.md](https://github.com/hfarhidzadeh/scopespool/blob/main/docs/architecture.md).

## Requirements

Python 3.9 or newer.

## Install

For a fresh checkout:

```bash
git clone https://github.com/hfarhidzadeh/scopespool.git
cd scopespool
```

From the repository root:

```bash
python -m pip install -e .
python -m pip install -e '.[embeddings]'   # optional: semantic vectors
```

The installed package and primary command are `scopespool`. The earlier
`memvane` command is an alias, and Python imports use `dynmemory`. The default
database is `.memora.sqlite3` for compatibility with existing stores. Use
`--db` to select another path.

Or run from a checkout without installing:

```bash
PYTHONPATH=src python -m dynmemory --help
```

## Quick start

```bash
scopespool --db ./agent-memory.sqlite3 init
scopespool --db ./agent-memory.sqlite3 add \
  "Prefer SQLite for local memory storage." \
  --type user_preference --key storage.backend --importance 0.8
scopespool --db ./agent-memory.sqlite3 add \
  "The agent's memory must stay on the user's machine." \
  --type technical_constraint
scopespool --db ./agent-memory.sqlite3 search "SQLite"
scopespool --db ./agent-memory.sqlite3 list
```

The `add` command prints each new memory's ID. Use `scopespool link <source-id>
<target-id> --relation supports` to connect two active memories; searching one
can then also retrieve the other.

Bad input (an unknown ID, a confidence above 1, a missing file) prints a
one-line `scopespool: error: ...` message and exits with status 1.

### From Python, with more than one user

Each memory belongs to a channel, and a search runs as a set of viewers who
see only the channels they all belong to:

```python
from dynmemory import MemoryStore

with MemoryStore("team-memory.sqlite3") as store:
    store.join_channel("design", "alice")
    store.join_channel("design", "bob")
    store.join_channel("alice-dm", "alice")

    store.for_writer("bob").add_memory(
        "Launch moved to Thursday.", "fact", channel="design", memory_key="launch.date")
    store.for_writer("alice").add_memory(
        "Alice prefers launch notes as bullet points.", "user_preference", channel="alice-dm")

    for viewers in (["alice"], ["bob"], ["alice", "bob"]):
        hits = store.for_viewers(viewers).search("launch")
        print(viewers, [hit.memory.content for hit in hits])
```

```text
['alice'] ['Launch moved to Thursday.', 'Alice prefers launch notes as bullet points.']
['bob'] ['Launch moved to Thursday.']
['alice', 'bob'] ['Launch moved to Thursday.']
```

Alice's direct-message memory is hidden from Bob and from the two of them
together. See [Channels and viewers](https://github.com/hfarhidzadeh/scopespool/blob/main/docs/guide/channels_and_viewers.md#channels-and-viewers) for writers,
admins, retraction and disputes.

## Documentation

The detailed guides are separate pages:

- [Links, retrieval, embeddings, and pruning](https://github.com/hfarhidzadeh/scopespool/blob/main/docs/guide/links_and_retrieval.md): how links and versions work, how search ranks memories, the embedding backends, and pruning.
- [Channels and viewers](https://github.com/hfarhidzadeh/scopespool/blob/main/docs/guide/channels_and_viewers.md): channels, viewers, retraction, disputes, encryption at rest, the local server, and the command line.
- [Evaluation](https://github.com/hfarhidzadeh/scopespool/blob/main/docs/guide/evaluation.md): the synthetic set and the LongMemEval experiments.
- [Architecture](https://github.com/hfarhidzadeh/scopespool/blob/main/docs/architecture.md): the design rules and the write path.

## Run tests

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

See the [experiment reproduction guide](https://github.com/hfarhidzadeh/scopespool/blob/main/docs/experiment_reproduction.md) for
the current annotation snapshot, runtime versions, and commands that save
fresh results to a scratch directory.

## Next research steps

1. Independently review answer evidence and supersession, starting with the
   seven cases that need older evidence. Freeze reviewed labels and a grouped
   holdout before model tuning. [Evidence review packet](https://github.com/hfarhidzadeh/scopespool/blob/main/docs/longmemeval_evidence_review_packet.md)
2. Rerun the ranking comparison on reviewed evidence. The lexical pilot uses
   supplied intent and update edges to compare demotion with whole-turn
   archival. [History retrieval pilot](https://github.com/hfarhidzadeh/scopespool/blob/main/experiments/results/longmemeval_history_retrieval_pilot.md)
3. Compare a selective update detector with the shipped baselines on held-out
   cases. Measure wrong targets, false fires, and historical evidence loss.
   [Earlier Qwen diagnostic](https://github.com/hfarhidzadeh/scopespool/blob/main/experiments/results/failed_update_detection_qwen2.5-coder-1.5b/README.md)
4. Build a reviewed set of paraphrase and near-match pairs for disputes, then
   measure equivalence errors and confirm audience and authority behavior.
5. Measure retention benefit, latency, storage growth, and audience isolation
   as the private retention design advances. Expand retraction tests around
   captured provenance before trying model-guided consolidation.
