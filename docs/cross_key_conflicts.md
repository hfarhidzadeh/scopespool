# Conflicts between memories with different keys

DRAFT design note — awaiting project owner review; nothing here is built.

This is step 27 of the project plan. It states the problem, the constraints a
design must keep, and some candidate designs with their trade-offs. It does not
choose one.

## 1. The problem

Claim resolution works per key. For one channel key, a read replays the
visible, non-stale claims and labels each `current`, `disputed`, `agrees` or
`overruled` (see [architecture](architecture.md), "Audience and claim
resolution"). Two claims that sit under different keys are never compared. The
architecture doc lists "semantic conflict detection across different keys"
under "What is not built".

**Example 1: two names for one slot.** In channel `#team`, Alice writes
`home_city` = "Boston". Later Bob writes `lives_in` = "Paris", about the same
subject. Each key has one claim, so each is `current`. `disputes()` returns
nothing. A reader sees two confident, incompatible facts.

**Example 2: a supersedes link that cannot form.** Alice writes `home_city` =
"Boston" and then, as a correction, `lives_in` = "Paris". Resolution replaces
a claim by the same speaker, but only within a key. The older claim is not
replaced. A stored `supersedes` link between channel memories would settle it,
but nothing creates that link unless the caller already knows the two memories
are related, which is the thing to detect.

**Example 3: audience changes the answer.** `home_city` = "Boston" is in
`#team`. `lives_in` = "Paris" is in a private channel `#ops`. Carol is in
`#team` only. For Carol there is no conflict and none may be shown. Dana is in
both channels, so for Dana there is one. The same pair is a conflict for one
viewer and not for another. A stored `contradicts` link would already behave
this way, because a result only reports `contradicts` links to active, visible
memories; the gap is that nothing creates the link.

The failure to avoid is a design that finds the pair globally and then filters
the result, because the finding itself can leak.

## 2. Constraints

Any design must keep these existing rules.

1. **Audience filtering.** A memory a viewer cannot see must not influence
   what that viewer sees. That includes whether a conflict is flagged, its
   status and its count. [Rule 1](multi_user_memory_review.md) (section 7.3)
   defines visibility; membership is read at each call and stale memories are
   never visible. The tests are
   [audience_noninterference.py](../experiments/audience_noninterference.py)
   ([results](../experiments/results/audience_noninterference.md)),
   [audience_write_outcomes.py](../experiments/audience_write_outcomes.py),
   and [evermembench_audience.py](../experiments/evermembench_audience.py),
   whose [leak-fault run](../experiments/results/evermembench_audience_minilm_fault.md)
   shows the harness catches a planted leak. The unit test is
   [test_audience_noninterference.py](../tests/test_audience_noninterference.py).
2. **Read-time resolution.** Status is computed at read time from what the
   audience can see (`_replay`, `_claim_view` in
   [store.py](../src/dynmemory/store.py)). Nothing derived from hidden
   memories may be stored as a result a viewer reads.
3. **Retraction and rebuild.** Retracting a message must bring back whatever
   it had replaced, and rebuild of stale memories must not leave a derived
   cross-key fact behind. Anything persisted needs a source lineage like other
   derived memories.
4. **No model calls in the shipped store.** Detection may be pluggable, as
   `claim_equivalence` and the update detectors in
   [detection.py](../src/dynmemory/detection.py) are, but the shipped default
   must not call a language model or a network service.
5. **Existing evidence about detectors is weak.** On LongMemEval none of the
   baseline update detectors was usable at its defaults
   ([results](../experiments/results/longmemeval_detector_baselines.md),
   README, "Equivalence and update detection"). A design must not depend on a
   semantic detector being accurate.
6. **Section 7.9 limits.** The review says slot detection and slot ownership
   need information the rules take as given
   ([7.9](multi_user_memory_review.md)). Cross-key detection is a form of slot
   detection, so it is outside what the current rules claim to solve.

## 3. Candidate designs

### A. Declared key aliases (schema)

*Change.* A channel (or the store) holds a table of key groups, for example
`{home_city, lives_in}`, written by an admin or a delegate of the keys. Claim
resolution treats all keys in a group as one slot. The alias table itself is
public to channel members, or per channel.

*Read cost.* One lookup per key to find its group, then the existing replay
over the union of visible claims. Cost grows with group size only.

*Audience isolation.* Resolution already runs over visible claims. The alias
table is a declaration, not derived from memories, so it carries no hidden
content. Open question: an alias declared in a channel the viewer cannot see
must not take effect for that viewer.

*Failure modes.* Nobody declares the alias, so nothing is found. A wrong
alias merges slots that differ (`home_city` and `work_city`). Merging changes
which claims replace which, so a bad alias can overrule valid claims. Aliases
added later change history at the next read, which may surprise users.

*Tests.* Planted fault: compute group membership over all channels, not the
viewer's; the noninterference experiments must fail. Positive control: a
pair of aliased keys with two speakers must give the same table as the same
pair written under one key. Negative control: two unaliased keys with
conflicting values must stay separate. Retraction: remove the alias and the
claims must return to per-key resolution. Decision rules (thresholds, trial
counts) fixed in a pre-registration before the run, as in the existing
experiments.

### B. Pluggable cross-key detector that only flags

*Change.* A protocol like `UpdateDetector`, for example
`CrossKeyDetector(claim, others) -> Optional[Flag]`, set on the store. At read
time, `disputes()` (or a new `cross_key_flags()`) runs the detector over the
viewer's visible claims and returns pairs as `possible_conflict`. It never
changes a claim's status, never writes a link and never resolves anything. The
default is a no-op.

*Read cost.* Pairwise comparison over visible claims in a channel, so up to
quadratic in the number of keys. Needs candidate pruning (same subject, same
channel) or a cache. A cache would have to be keyed by the visible set, not
global, to keep isolation.

*Audience isolation.* The detector receives only claims the viewer can see.
The same pair of claims must get the same answer whatever else exists in the
store. A stateful or learned detector that trains on all memories breaks this
and must be refused.

*Failure modes.* The baseline evidence says semantic detectors are poor at
their defaults, so false flags and misses are expected. False flags cost user
attention. A flag is advice, not truth: the same wrong flag could be shown
repeatedly. Nondeterministic detectors break the equality checks that the
noninterference experiments need.

*Tests.* Positive control: planted pairs with known conflicts across keys,
detected for a viewer who sees both. Negative controls: the same pair with one
side hidden must produce no flag and a byte-identical output to a store that
never had the hidden claim; unrelated key pairs must not be flagged beyond a
pre-set false-flag rate. Planted fault: a detector run over all memories and
filtered afterwards, which must fail noninterference. Real text: LongMemEval
knowledge-update pairs, as in
[longmemeval_cross_user_disputes.py](../experiments/longmemeval_cross_user_disputes.py),
with keys deliberately renamed per side.

### C. Offline candidate generation with human confirmation

*Change.* A separate job (outside the read path, possibly using a model
supplied by the user) proposes alias or conflict candidates per audience.
A human with authority confirms them. Confirmed items become design A
aliases or stored `contradicts`/`supersedes` links with a source lineage.

*Read cost.* None beyond design A once confirmed. The job's cost is outside
the store.

*Audience isolation.* The weakest point. A job that sees all memories can
propose a candidate that reveals hidden content to whoever reviews it. The
job must run per audience (per channel set) and a reviewer may only see
candidates built from memories they can see. A candidate whose sources span
channels needs the plain intersection of those channels, as summaries do in
section 7.3 of the review.

*Failure modes.* Review backlog. Confirmed links outlive their sources unless
the lineage cascades: retracting a source message must stale the confirmed
link and a rebuild must not recreate it. Reviewers may confirm without
reading.

*Tests.* Planted fault: a candidate job that reads all channels; a reviewer
outside a channel must never see its text. Retraction canary: confirm a link,
retract one source, and the link must go stale and disappear for every
viewer ([test_audience_retraction_canary.py](../tests/test_audience_retraction_canary.py)
covers the existing pattern). Positive control: planted candidates are found.
Negative control: a store with no related keys proposes nothing above a
pre-set rate.

## 4. Trade-offs

| | A aliases | B flag-only detector | C offline + confirm |
| --- | --- | --- | --- |
| Finds undeclared conflicts | no | yes | yes |
| Changes resolution | yes | no | yes, after confirmation |
| Read-time cost | small | possibly large | small |
| Depends on detector quality | no | yes | yes, but a human checks |
| Isolation risk | low | low if stateless | highest |
| Needs a person | to declare | to read flags | to confirm |

These can be combined, for example B to suggest and A to record. That is a
choice for the owner.

## 5. Evidence needed before choosing

- How often cross-key conflicts happen in real use, and whether the keys are
  usually chosen by one agent or by many. If one writer picks all keys,
  naming conventions may remove most of the problem. This is not measured.
- A labelled set of cross-key pairs (conflict, compatible, unrelated) with
  human labels, built the way the LongMemEval labels were reviewed.
- What a flagged-only result costs a reader, compared with silence, on that
  set.
- Whether any available detector beats a trivial baseline on that set. The
  existing baselines were not usable on LongMemEval, so the starting
  expectation is poor.
- The read-time cost at realistic claim counts per channel.
- Whether a wrong alias or wrong flag is worse than a missed one for the
  intended users.

Before running anything, pre-register the decision rules and a planted fault
for each design.

Choosing a design, and any hypothesis about which works better, is the
project owner's decision.
