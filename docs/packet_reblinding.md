# Re-blinded review packets

`experiments/reblind_review_packets.py` writes re-blinded copies of the
LongMemEval human-review packets. Running it for real reviewers and handing
out packets is the project owner's job. This document and the tool only make
that possible.

## Why

An exploratory AI-agent ballot pilot committed per-item answers: pair answers
for P001-P048 (`experiments/results/longmemeval_agent_reworded_disputes_*.json`,
`docs/paraphrase_agent_comparison.md`) and evidence-case references such as E029
(`docs/agent_review_*_provenance.md`, `docs/evidence_consensus_exploratory.md`).
**Those answers come from AI agents. They are not human labels** and must not
be treated as human review. A human reviewer who sees case ID "P017" could look
up what the agents said and be anchored by it. Fresh random IDs remove that
easy path.

## What the tool does

Inputs are packet directories produced by the existing builders
(`longmemeval_evidence_review_packet.py`, `longmemeval_paraphrase_review_packet.py`):
`reviewer/{instructions.md, batch_*.md | claim_pairs.md, ballot.json}` and
`coordinator/manifest.json` (read only to cross-check that the case IDs agree;
nothing from the manifest is copied to the output). The packet's reviewer ZIP,
if present, is only hashed.

- Replaces each case ID (E001.., P001..) with `R-` plus 8 random hex characters
  from `secrets` (OS entropy), and shuffles item order. Evidence batch files keep
  their original sizes, but items are mixed across batches, so batch membership
  no longer reveals the priority group.
- Replaces each benchmark session ID in evidence packets (for example
  `answer_...`) with `S-` plus 8 random hex characters, in session headers and
  turn labels (`S-xxxxxxxx:3`). The `answer_` prefix and the raw session IDs would
  otherwise link to committed files.
- Writes a blank `ballot.json` keyed by the new IDs, and copies `instructions.md`.
- Never writes the coordinator manifest, benchmark answers, priority batches,
  family labels, question IDs or source spans to the reviewer output. Reviewer
  item text is otherwise unchanged. Question IDs, source family, source session,
  and span are not in the reviewer files to begin with.
- Aborts if an item body mentions an original ID.
- Writes the key (`new ID -> original ID`, `new session ID -> original session ID`,
  SHA-256 of every input file) to `--key-out` with mode 0600, created exclusively.
  The tool refuses (exit 2) if the key path, or `--output`, resolves inside the
  repository working tree (symlinks are resolved; any ancestor containing `.git`
  also counts), or if the key is inside `--output`.

Fields checked against the committed agent-answer files (35 text files, listed by
`AGENT_ANSWER_GLOBS` in the script), by token match:

| Packet | Field | Found in agent files | Reviewer-facing? | Action |
|---|---|---|---|---|
| evidence | case ID | 67 of 70 | yes | replaced |
| evidence | question ID | 66 of 70 | no | not in reviewer files |
| evidence | session ID | 28 of 136 | yes | replaced |
| paraphrase | case ID | 48 of 48 | yes | replaced |
| paraphrase | source family | 11 of 12 | no | not in reviewer files |
| paraphrase | source question / session | 0 of 12 / 0 of 12 | no | not in reviewer files |

Row numbers are not present in either reviewer packet.

## Running

```sh
study=/path/outside/the/repo/review-study     # must not be inside the git tree
python3 experiments/longmemeval_evidence_review_packet.py --output "$study/evidence_original"
python3 experiments/longmemeval_paraphrase_review_packet.py --output "$study/paraphrase_original"

python3 experiments/reblind_review_packets.py \
  --evidence-packet "$study/evidence_original" \
  --paraphrase-packet "$study/paraphrase_original" \
  --output "$study/reblinded" \
  --key-out "$HOME/private-keys/reblind_key.json"
```

Give each reviewer a copy of `"$study/reblinded/evidence"` and
`"$study/reblinded/paraphrase"`. Do not give out the original packets, the key, or
the coordinator manifests. Every reviewer may receive the same re-blinded copy
(then one key serves both ballots), or you can run the tool once per reviewer.
Use `--seed` only in tests: it makes the IDs predictable and the tool warns when
it is used.

The steps after both ballots return (validation, coordinator decisions, the
frozen annotation snapshot and the reruns) are in the
[post-review runbook](longmemeval_postreview_runbook_2026-12-13.md).

After a reviewer returns a filled ballot, map it back and run the existing
adjudication scripts unchanged, with the original manifests (and the original
reviewer ZIP for paraphrases):

```sh
python3 experiments/reblind_review_packets.py --map-back \
  --key "$HOME/private-keys/reblind_key.json" --packet paraphrase \
  --ballot reviewer_a_paraphrase_ballot.json \
  --mapped-out "$study/reviewer_a/paraphrase_ballot.json"

python3 -I experiments/longmemeval_adjudicate_paraphrases.py \
  --manifest "$study/paraphrase_original/coordinator/manifest.json" \
  --packet "$study/paraphrase_original/longmemeval_paraphrase_reviewer_packet.zip" \
  --ballot-a "$study/reviewer_a/paraphrase_ballot.json" \
  --ballot-b "$study/reviewer_b/paraphrase_ballot.json" \
  --output "$study/paraphrase_comparison.json"
```

Map-back renames case IDs, and rewrites session IDs inside turn IDs and free text
(rationale, notes), so evidence ballots pass the turn-ID checks in
`longmemeval_adjudicate_ballots.py`. It rejects case IDs that are not in the key,
and warns if cases are missing. Build the packets only from the same data and
annotation files and the same seeds as the committed audit if you want the
original packets to match the earlier hashes (see the packet audit notes).

`--exposure` prints the counts below for any built packet directories.

## What it protects against, and what it does not

It protects against a reviewer matching an item to a committed agent answer by
case ID, session ID or batch position.

It does **not** protect against a reviewer who searches the repository for the
item's text. Measured with `--exposure` on packets built with the default seeds
(whitespace-normalised, verbatim match; JSON strings are decoded first):

| Packet | Items | Text found verbatim in agent-answer files | Text found in any committed text file |
|---|---|---|---|
| paraphrase | 48 | 48 (both claims in all 48) | 48 (both claims in all 48) |
| evidence | 70 | 0 (question text); 0 (user turns of 40+ characters) | 70 (question text) |

- Paraphrase: `experiments/results/longmemeval_agent_reworded_disputes_ai_pilot.json`
  holds both claims of every pair next to the agents' labels, so a text search
  recovers the agents' answers for all 48 pairs. The claim texts are also in the
  packet builder script itself. Re-blinding cannot fix this, and editing
  committed files was out of scope.
- Evidence: the committed agent-answer files do not contain the question text,
  but the question text is in `eval/longmemeval_knowledge_update_label_review.json`
  and the label-review sheets. Those hold AI-produced or AI-audited labels, which
  are also not human labels. Committed agent-derived evidence results refer to
  questions by question ID, which the reviewer never sees; a reviewer who finds a
  question ID by text search could link it to them.
- The benchmark dataset is public, so a reviewer could also look up the source
  conversations.

So reviewers should ideally not have repository access during review, and should
not search for item text. Hand over only the re-blinded folder.

## Checks

`tests/test_reblind_review_packets.py` covers: every item appears once with
unchanged text; map-back restores original IDs; round trips through the evidence
and paraphrase adjudication validators; no new ID occurs in any committed
agent-answer file; no output value equals an original ID; output order differs
(fixed test seed); a key path inside the repo is refused; the key mode is 0600;
and a planted fault that keeps the original IDs is detected by the leakage check
(773 findings on the real packets versus 0 normally).
