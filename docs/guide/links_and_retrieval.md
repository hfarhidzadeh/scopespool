# Links, retrieval, embeddings, and pruning

Back to the [README](../../README.md). This page covers links between memories, how search ranks them, the embedding backends, and pruning.

## Links and versions

A link reads **source, relation, target**: `link A B --relation depends_on`
means "A depends on B". The relations are `related_to`, `supports`,
`contradicts`, `depends_on`, and `supersedes`.

`supersedes` is special. `link NEW OLD --relation supersedes` archives OLD and
records NEW as its replacement, exactly as writing the same `--key` again does.
If NEW has no key, it takes over OLD's key, so later writes to that key
continue the same history. A memory can only supersede an older one; to bring
back earlier content, add it again as a new memory.

```bash
scopespool --db ./agent-memory.sqlite3 history <memory-id>
```

`history` accepts any version and prints all of them, newest first. If pruning
archived a keyed memory and the key is written again later, the new memory is
linked to the pruned one, so the history stays connected.

Databases created by version 0.1 stored key-rewrite links in the opposite
direction (old supersedes new). They are corrected automatically the first
time the database is opened. Manually written links, and links to memories
that no longer exist, are left unchanged.

Every write takes SQLite's write lock before reading anything, so several
processes can share one database file without two of them replacing the same
version at once.

### Links of a replaced fact

`--link-carryover` (before the command) decides what happens to a memory's
links when a newer version replaces it:

| Option | Behaviour |
| --- | --- |
| `keep` (default) | links stay on the old, archived version, so they stop counting |
| `copy` | links are copied to the new version when the replacement happens |
| `topic` | links stay where they are; search treats a link to any version of a fact as a link to its current version |

`copy` and `topic` give the same search results when `copy` was in effect for
every update: both connect the current version to everything any earlier
version was linked to. `copy` writes the duplicate links when an update
happens, so a database updated under `keep` and later searched with `copy`
behaves like `keep`, and copied links stay whichever option later searches
use. `topic` writes nothing and resolves links on every search. On
the provisional LongMemEval runs, carrying links over appeared to help mainly
because the updated memory keeps its connections
(see [LongMemEval](evaluation.md#longmemeval-knowledge-updates)).

## Retrieval

Without an embedder, each memory's lexical score is normalised by the best
match. With an embedder, the lexical and vector rankings are combined by
reciprocal rank fusion (RRF): each memory scores the sum of `1 / (60 + rank)`
over the rankings it appears in. Agreement counts for more than position: a
memory ranked second lexically and third by vector beats one ranked first by
either retriever alone. This stops holding far down the lists; a memory
ranked below about 60th in both rankings scores less than the top of a single
one. In both cases the matches are then expanded by one relationship hop:

- a linked neighbour that did not match directly scores
  `0.65 × weight × score of the match that links to it`;
- a direct match that is also linked to another direct match gets a bonus of
  `0.35 × weight × that match's score`.

Relation weights are `contradicts` 0.6, `supersedes` 0.55, `supports` 0.5,
`related_to` 0.45 and `depends_on` 0.45. Scores are only comparable within one
search. Equal scores rank the newer memory first.

Each result reports `matched_by` (any of `lexical`, `vector`, `graph`) and
`links`. `links` lists:

- the result's relationships to the other results;
- the links behind its graph score, even to a match cut off by `--limit`;
- every `contradicts` link to an active memory, even one outside the results
  or the `--type` filter, so a disputed memory always shows it is disputed.

Links to archived memories are never listed.

`score` only orders one search's results, so it cannot tell a strong best match
from a weak one. Each result therefore also carries the raw signals behind it,
which are comparable across searches: `lexical_score` (the BM25-style score),
`vector_score` (cosine similarity, 0 below the embedder's `min_similarity`) and
`coverage` (the share of the question's inverse-document-frequency mass that
the memory contains; a rare question word that no memory contains counts
against every memory). Each is 0 when the memory did not match that way. A
caller can use them to stay silent when even the best match is weak; see
[LongMemEval: silence](evaluation.md#longmemeval-silence).

A search without viewers counts as an access, which protects memories from
pruning. Use `search --peek` (or `record_access=False` in Python) for exploratory
or evaluation queries that should not affect pruning. A search for named viewers
(`--viewers`, `for_viewers`, the server) does not count by default, because the
counters belong to the memory and every member who can see it would see them change;
`--record` (or `record_access=True`) opts into shared tracking.

Searches rank without holding SQLite's write lock; a counted read is recorded
afterwards in a short write transaction, only for memories still active and
visible. If an applied prune lands between the two, the memory is archived and
that read is not counted (the prune wins the race; before, the read could have
saved it).

A caller can also track access privately for one named reader.
Ordinary pruning follows the shared policy. Recently used memories that it
archives appear in the reader's personal list while still visible to that
reader.

```python
reader = store.for_viewers("alice")
reader.search("SQLite", record_private_access=True)
retained = reader.list_retained_memories()
```

```bash
scopespool --viewers alice search "SQLite" --private
scopespool --viewers alice retained --limit 20
```

The CLI is a trusted local caller: whoever runs it can name any viewer. Over the
server, `search` accepts `record_private_access` and `list_retained_memories`
returns the caller's own list; both work only for the token's member and refuse
any audience or member argument.

Private tracking is opt-in. See the [private retention contract](../per_viewer_retention.md)
for the schema upgrade, the 90-day activity window, and membership and
retraction behavior.

## Embeddings

Choose a backend with `--embedder` before the command:

```bash
scopespool --db ./agent-memory.sqlite3 --embedder ngram search "invoice"
scopespool --db ./agent-memory.sqlite3 --embedder sentence-transformers search "short responses"
```

| Backend | Needs | Finds | Default `--min-similarity` |
| --- | --- | --- | --- |
| `ngram` | nothing | spelling and word-form variants ("invoice" for "invoices"); no notion of meaning | 0.25 |
| `sentence-transformers` | the `embeddings` extra | paraphrases ("short responses" for "concise answers") | 0.3 |

`--min-similarity` is the cosine similarity a memory needs to count as a
vector match. Both defaults are starting points: tune them on your own
labelled data.

The sentence-transformers backend uses `all-MiniLM-L6-v2` unless
`--embedding-model` names another model. The weights are downloaded from
Hugging Face once unless they are already cached; set `HF_HUB_OFFLINE=1` to
forbid network access. Texts are always embedded on your machine; there is no
hosted-API backend.

Vectors are stored in the database per model. Memories that have no vector
from the current model (for example, ones added without `--embedder`, or after
switching models) are embedded at the next search. Similarity is computed in
pure Python, which is fine for thousands of memories but not millions.

From Python:

```python
from dynmemory import MemoryStore, NGramHashEmbedder

store = MemoryStore("agent-memory.sqlite3", embedder=NGramHashEmbedder())
```

Any object with a `name`, a `min_similarity`, and a `__call__(texts)` that
returns one vector per text works as an embedder.

## Pruning

Each active memory gets a retention score:

```
importance × confidence × exp(−idle_days / decay_days) × (1 + 0.25 × ln(1 + accesses))
```

`idle_days` counts from the last access, or from creation if the memory was
never accessed. Memories idle for at least `--min-age-days` that score below
`--threshold` are candidates. Pruning is a dry-run by default:

```bash
scopespool --db ./agent-memory.sqlite3 prune --min-age-days 30
scopespool --db ./agent-memory.sqlite3 prune --decay episode=14 --decay task=30
scopespool --db ./agent-memory.sqlite3 prune --min-age-days 30 --apply
scopespool --db ./agent-memory.sqlite3 list --include-archived
scopespool --db ./agent-memory.sqlite3 restore <memory-id>
```

- `--decay KIND=DAYS` gives one memory type its own decay (repeatable);
  other types use `--decay-days` (default 90).
- `--protect-importance` (default 0.9) exempts memories at or above that
  importance; `--protect-importance none` exempts nothing.
- In Python, `store.prune(..., details=False)` returns `PruneSummary` items
  (id, score, kind, importance, last activity) without reading content; an
  applied prune makes the same changes either way. On the command line,
  `prune --summary` prints those fields.
- `restore` reactivates a pruned memory and resets its last-access time, so it
  gets a fresh `--min-age-days` window. A memory that was superseded cannot be
  restored, because its replacement is the current version.
