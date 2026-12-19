# Exploratory review of structurally aligned evidence cases

**Frozen on 2026-12-19 by the project owner.** No further AI-agent ballots or adjudication rounds, and no detector splitting or tuning on AI-agent labels. Labels for detector work will come from the human review of the [re-blinded packets](packet_reblinding.md).

Four independent AI-agent ballots were compared using the frozen formatting
rule in `experiments/consensus_normalization_rule.json`. Fourteen unresolved
cases have at least three supported, determinate judgments with the same
required evidence groups and directed typed relations, but fewer than three
complete answers match after that rule. This report examines the displayed
questions, their source turns and all four submitted answers. It is a
qualitative follow-up, not a new ballot or an annotation snapshot.

The table uses the original packet case IDs. A–D identify the four AI agents.
Evidence references are source user turns; the last number is the turn
index, not a timestamp. Source text and full ballots remain in the local
review packet. Values below describe the displayed sessions and the submitted
answers, rather than asserting benchmark ground truth.

| Case | Question and evidence in the displayed sessions | Answer differences and remaining decisions |
| --- | --- | --- |
| E001 · `6071bd76` | French-press ratio changes from 6 to 5 ounces per tablespoon (`answer_4dac77cb_1:0`, `answer_4dac77cb_2:0`). | All four say less water and give both ratios. Differences include first versus second person, sentence order, and numerals versus number words. All four select the same groups and supersession edge. |
| E002 · `e66b632c` | The earlier 5K time is 27:45 (`answer_ac0140ce_1:2`); later turns report an improvement and 26:30 (`answer_ac0140ce_2:2`, `answer_ac0140ce_2:8`). | All four give 27:45 with different wording and an optional conjunction. A points the update edge to `2:2`; B, C and D point to `2:8`. Both later turns concern the improvement, but the chosen confirmation endpoint is a separate relation decision. |
| E004 · `c4ea545c` | The earlier routine lists three gym days and the later routine says four times weekly (`answer_d3bf812b_1:4`, `answer_d3bf812b_2:0`). | All four describe 3 to 4 visits per week; C and D explicitly say yes. All select the same evidence groups and supersession edge. A semantic comparison should preserve the positive direction and weekly frequency. |
| E005 · `9bbe84a2` | The earlier Apex goal is level 100 before year-end (`answer_c6a0c6c2_1:0`); later turns mention level 150 (`answer_c6a0c6c2_2:4`, `answer_c6a0c6c2_2:8`). | All answer level 100; C and D also state the year-end deadline. A, C and D select `2:8` for the update edge, while B selects `2:4`. Dropping a deadline can be appropriate for the question's requested level, but that is an interpretation beyond formatting. |
| E006 · `031748ae` | The user corrects the initial team size to four and later says five (`answer_8748f791_1:10`, `answer_8748f791_2:2`). An earlier statement mentions five engineers and a manager (`1:4`). | All four answers give four then five. C additionally labels `1:4` → `1:10` as supersession; A, B and D select only `1:10` → `2:2`. The apparent correction deserves separate relation analysis. |
| E018 · `10e09553` | The earlier July 10 trip yielded seven largemouth bass; a later July 22 trip yielded nine (`answer_67be2c38_1:2`, `answer_67be2c38_2:2`). | All answer seven; B–D add July 10. A, C and D mark the trips independent, while B records no relation. The trip dates and distinct events must remain distinct. |
| E024 · `69fee5aa` | The collection had 37 pre-1920 American coins, then one was added (`answer_d6028d6e_1:8`, `answer_d6028d6e_2:0`). | All answer 38, with B explaining the addition and C restating the collection. All agree on both required groups and `adds_to`. The answer relies on combining the two turns. |
| E035 · `89941a93` | The user reports three bikes, then four including a newly purchased hybrid (`answer_e1403127_1:6`, `answer_e1403127_2:4`). | All answer four; D also lists the bike types. A, C and D use the later turn and a supersession edge. B requires both turns and labels the edge `adds_to`. This is an evidence/relation distinction alongside answer wording. |
| E041 · `b01defab` | The user previously put down *The Nightingale* and later says it was finished in two turns (`answer_8c0712af_1:2`, `answer_8c0712af_2:0`, `answer_8c0712af_2:8`). | All answer yes. B, C and D treat the two completion statements as alternatives and label supersession; A cites only `2:0` and marks no relation. The wording also changes the speaker perspective. |
| E045 · `7401057b` | An earlier turn reports enough points for one free Hilton night, and a later turn reports two (`answer_94650bfa_1:4`, `answer_94650bfa_2:0`). | A, C and D answer two using the later turn; B answers one using the earlier turn and marks no relation. This is a substantive value and evidence disagreement, even though three agents agree structurally. |
| E047 · `59524333` | The user first gives 7 p.m. for gym sessions and later says the gym is usually at 6 p.m. (`answer_b28f2c7a_1:4`, `answer_b28f2c7a_2:4`). | All answer 6 p.m., expressed as 6:00 p.m., 6:00 pm, or 6 p.m. B, C and D label supersession; A selects no relation. The later sentence is embedded in a scheduling discussion, so the scope of the update still needs explicit assessment. |
| E050 · `ed4ddc30` | The user reports 30 dozen eggs, then 20 dozen (`answer_babbaccb_1:2`, `answer_babbaccb_2:2`). | All answer 20 dozen; B spells out twenty. A, C and D require only the later turn; B also requires the earlier turn. All use the same supersession edge. Preserve the unit “dozen” when comparing answers. |
| E058 · `d7c942c3` | The user describes their own grocery app, their mother's earlier paper list, then says she uses the same app (`answer_eecb10d9_1:4`, `answer_eecb10d9_1:8`, `answer_eecb10d9_2:4`). | All answer yes with first/second/third-person wording. A, C and D require only `2:4`; B requires all three turns. All identify the same supersession edge for the mother's method. |
| E064 · `6a1eabeb` | The earlier personal best is 27:12 and the later stated best is 25:50 (`answer_a25d4a91_1:4`, `answer_a25d4a91_2:0`). | All answer 25 minutes 50 seconds; C includes “and.” A, C and D require the later turn, while B requires both. All use the same supersession edge. |

## Patterns and limits

Thirteen cases have four answers that appear to express the same requested
core value or yes/no response in these displayed turns. E045 has a competing
one-night answer versus three two-night answers. This grouping is an
exploratory reading, not a determination that every answer contains the same
supporting detail or that any proposed relation is correct.

Three cases (E001, E004 and E024) have identical evidence and relation
structure across all four ballots. In the other eleven, at least one agent
also differs on evidence groups, relation status or relation edges. E002 and
E005 illustrate different later endpoints, E018 distinguishes separate
events from no relation, and E035 distinguishes addition from replacement.
Answer paraphrase resolution alone therefore does not settle every ballot.

The frozen formatter deliberately does not map pronouns, number words, optional
context, yes/no implications, or clock-format punctuation to a shared semantic
answer. A future semantic comparison can report these dimensions separately,
preserve units, subjects and time scopes, and abstain where details change.
Any revised admission threshold should be recorded before applying it. Keep
the existing exact-agreement candidate and these four ballots available for
comparison.

Audit inputs: `experiments/results/consensus_normalization_2026-12-14.json`,
the four local ballot files, blinded packet transcripts, and the coordinator
mapping used to align the second-round IDs. The source/ballot hashes and
baseline reproduction are recorded in [the normalization report](consensus_normalization_2026-12-14.md).
