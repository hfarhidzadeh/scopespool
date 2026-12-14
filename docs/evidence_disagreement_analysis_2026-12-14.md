# Evidence ballot disagreement audit — December 14, 2026

**Exploratory AI-agent audit only.** These ballots are not human judgments or validated ground truth. The mechanical checks below verify source-turn membership and chronological ordering; they cannot establish that an answer or relation is semantically correct.

## Summary

The two ballots cover 70 cases. The existing comparison flags 66: six of seven priority overlap cases, 18/19 other flagged cases, and 42/44 remaining cases. Only four cases meet the conservative exact-agreement rule for the candidate. Field differences overlap, so counts below are not mutually exclusive.

| Difference field | Flagged cases |
|---|---:|
| answer wording | 41 |
| relation edges | 35 |
| relation status | 34 |
| evidence status | 11 |
| evidence groups | 38 |

All cited required-evidence references map to shown source user turns: invalid references **0**. Relation endpoints were present and their source chronology was nondecreasing: nonchronological edges **0**. These checks do not decide if an edge means supersession, addition, or no relation.

## Flagged cases

| Packet case | Source question | Batch | Differences |
|---|---|---|---|
| E001 | `6071bd76` | older_required_overlap | answer wording |
| E002 | `e66b632c` | older_required_overlap | answer wording, relation edges |
| E003 | `c6853660` | older_required_overlap | answer wording |
| E004 | `c4ea545c` | older_required_overlap | answer wording |
| E005 | `9bbe84a2` | older_required_overlap | answer wording, relation edges |
| E006 | `031748ae` | older_required_overlap | answer wording |
| E008 | `9ea5eabc` | other_flagged | answer wording, relation status, relation edges |
| E009 | `618f13b2` | other_flagged | evidence status, relation status, relation edges |
| E010 | `0ddfec37` | other_flagged | answer wording, evidence groups, relation status |
| E011 | `42ec0761` | other_flagged | answer wording, relation status |
| E012 | `0977f2af` | other_flagged | answer wording, evidence groups |
| E013 | `89941a94` | other_flagged | answer wording, evidence groups, relation status, relation edges |
| E014 | `26bdc477` | other_flagged | evidence groups, relation edges |
| E015 | `07741c44` | other_flagged | answer wording |
| E017 | `50635ada` | other_flagged | evidence groups |
| E018 | `10e09553` | other_flagged | answer wording, relation status, relation edges |
| E019 | `dfde3500` | other_flagged | answer wording |
| E020 | `cf22b7bf` | other_flagged | answer wording, relation status |
| E021 | `41698283` | other_flagged | answer wording, evidence groups |
| E022 | `5c40ec5b` | other_flagged | evidence groups |
| E023 | `2133c1b5` | other_flagged | evidence groups |
| E024 | `69fee5aa` | other_flagged | answer wording |
| E025 | `a2f3aa27` | other_flagged | relation status |
| E026 | `07741c45` | other_flagged | answer wording, evidence groups, relation status, relation edges |
| E027 | `5831f84d` | remaining | answer wording, relation edges |
| E028 | `06db6396` | remaining | evidence groups, relation edges |
| E029 | `e493bb7c` | remaining | evidence status, relation status |
| E030 | `c7dc5443` | remaining | evidence status, relation status |
| E031 | `2698e78f` | remaining | evidence status, relation status |
| E032 | `b6019101` | remaining | answer wording, evidence groups, relation status, relation edges |
| E033 | `08e075c7` | remaining | answer wording, evidence groups, relation status, relation edges |
| E034 | `f9e8c073` | remaining | answer wording, evidence groups, relation status, relation edges |
| E035 | `89941a93` | remaining | evidence groups, relation edges |
| E036 | `72e3ee87` | remaining | answer wording, relation edges |
| E037 | `3ba21379` | remaining | evidence groups, relation edges |
| E038 | `603deb26` | remaining | evidence status, relation status |
| E039 | `1cea1afa` | remaining | evidence status, relation status |
| E040 | `18bc8abd` | remaining | evidence groups, relation status, relation edges |
| E041 | `b01defab` | remaining | answer wording, evidence groups, relation status, relation edges |
| E042 | `0f05491a` | remaining | answer wording, evidence groups, relation edges |
| E043 | `a1eacc2a` | remaining | evidence status, relation status |
| E044 | `0e4e4c46` | remaining | evidence groups, relation status, relation edges |
| E045 | `7401057b` | remaining | answer wording, evidence groups, relation status, relation edges |
| E046 | `4d6b87c8` | remaining | answer wording, evidence groups, relation status, relation edges |
| E047 | `59524333` | remaining | answer wording, relation status, relation edges |
| E048 | `6aeb4375` | remaining | answer wording, evidence groups, relation status, relation edges |
| E049 | `cc5ded98` | remaining | answer wording, evidence groups, relation status, relation edges |
| E050 | `ed4ddc30` | remaining | answer wording, evidence groups |
| E051 | `affe2881` | remaining | evidence status, relation status |
| E053 | `01493427` | remaining | answer wording, evidence groups, relation edges |
| E054 | `45dc21b6` | remaining | evidence status, relation status |
| E055 | `852ce960` | remaining | evidence status, relation status |
| E056 | `6a27ffc2` | remaining | answer wording, evidence groups, relation edges |
| E057 | `830ce83f` | remaining | answer wording, evidence groups, relation status, relation edges |
| E058 | `d7c942c3` | remaining | answer wording, evidence groups |
| E059 | `ba61f0b9` | remaining | answer wording, evidence groups, relation status, relation edges |
| E060 | `7a87bd0c` | remaining | evidence status, relation status |
| E061 | `dad224aa` | remaining | answer wording, evidence groups, relation edges |
| E062 | `71315a70` | remaining | answer wording, evidence groups, relation edges |
| E063 | `8fb83627` | remaining | answer wording, evidence groups, relation status, relation edges |
| E064 | `6a1eabeb` | remaining | evidence groups |
| E066 | `184da446` | remaining | answer wording, evidence groups, relation edges |
| E067 | `db467c8c` | remaining | evidence groups |
| E068 | `4b24c848` | remaining | evidence groups, relation edges |
| E069 | `ce6d2d27` | remaining | answer wording, evidence groups, relation status, relation edges |
| E070 | `e61a7584` | remaining | evidence groups |

## Priority overlap cases

The seven priority IDs are listed below. Six are flagged; E007 matches on the comparison fields used by the adjudication tool, but it remains an AI-only agreement and is not validated ground truth.
- E001 / `6071bd76`: answer wording
- E002 / `e66b632c`: answer wording, relation edges
- E003 / `c6853660`: answer wording
- E004 / `c4ea545c`: answer wording
- E005 / `9bbe84a2`: answer wording, relation edges
- E006 / `031748ae`: answer wording

## Interpretation

Answer wording differences alone do not necessarily indicate factual disagreement. Evidence-group differences and typed-edge differences require semantic inspection because they change which facts the answer depends on or which update relation is asserted. The mechanical audit found no bad evidence IDs and no backwards source ordering among the submitted edges; this does not resolve the 66 flagged cases. The agreement-only candidate is correspondingly small and remains exploratory. Do not tune detectors or claim held-out performance from it.

Audit data and hashes are in `data/review_2026-12-13/evidence/disagreement_summary.json`.
