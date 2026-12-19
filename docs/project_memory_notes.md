# ScopeSpool project memory notes

Updated 2026-12-19. The post-split retention verification, the Stage C literature corrections, and the open human evidence decisions are recorded below.

Layout: dated sections, oldest first. Superseded lines are kept and marked "Superseded (date)" with a pointer to what replaced them. Dates come from the text, the linked results, or the commit that added the line.

## 2026-11-24 Stage B, spot check, retraction and link carryover

### Stage B and links

- The [Stage B run](../experiments/results/longmemeval_shared_workspace.md) covered 601 workspaces and 18,177 reads. There were zero observed leaks, all rankings matched their visibility reference, and all 2,704 visible canaries were found. Owner RR@10 was 0.6464 with filtering before ranking and 0.6568 with filtering after ranking over all candidates. The difference of −0.0104 was within the preset 0.02 margin.
- The [`links-ignore` fault](../experiments/results/longmemeval_shared_workspace_fault_links_ignore.md) exposed 1,450 hidden link endpoints in 408 reads. Only 175 reads matched their reference. All six Stage B fault controls showed their expected pattern.
- Stage B uses real text in constructed workspaces with silent reads. A subsequent [cross-user dispute experiment](../experiments/results/longmemeval_cross_user_disputes.md) tested exact restatements. The reworded pairs await independent review.
- Rebuild should carry links over, preserving source IDs and audience/workspace scope. Rebuild drops links whose other end has no live counterpart (retracted without a rebuild, or pruned). It does not check reader scope: reads filter links by audience as for any link.

### Spot check

- The reviewed output contains 20 control rows and 40 built rows. Controls: 18 `owner`, 1 `other` (R21), and 1 `unsure` (R23). Built: 34 `other`, 5 `unsure` (R11, R27, R30, R34, R59), and 1 `owner` (R55).
- Six built rows needing trace were checked against their workspace plans; none was a leak. The reviewed outcome is therefore 0 of 40 sampled hits leaking, subject to the documented sample and synthetic access-structure limits.
- The key contains arm, workspace, and speaker metadata. The historical comparison's 52/60 (86.7%) measures agreement with arm expectations. The workspace traces resolved all six built rows requiring follow-up. See the [spot-check outcome](../experiments/results/spot_check/outcome.md).

### Retraction

- Synthetic canaries: 500/500 trials held determinism, specificity, erasure, exact-source rebuild, and keyed-backup checks.
- Real LongMemEval text: 200/200 trials held determinism, specificity, erasure, read isolation, exact-source rebuild, and keyed-backup checks. Undeclared copied text remains a known limitation (398/398 such copies stayed readable).
- Treat links/source lists as required rebuild lineage. They are the mechanism that lets retraction identify stale derived memories; text copied without declared provenance cannot be safely rebuilt or erased.

### Implementation follow-up

- `MemoryStore.rebuild_stale` now carries links from a stale derived memory to its rebuilt replacement. The other end must be live, or stale with a live rebuild (the link then points at the rebuild). Supersession edges remain separate; links to pruned endpoints, or to endpoints retracted without a rebuild, are not resurrected.
- Added regression tests for live-link carryover, both-ends rebuild in either order, no carry to a pruned or non-rebuilt neighbour, and atomicity. The full suite (435 tests) passes.
- Run 2 (first carry-over): all 7 rules held; linked reads identical 896, same-ranking 4, different 0. Review found a gap where two linked memories both lose a source (the link was lost because the link was copied only if the other end was live at that moment); the 4 residual queries disappeared after the fix, which is consistent with that cause but was not traced query by query. Fixed: a stale end now stands for the memory that rebuilt it, and links are carried in the same transaction as the rebuild.
- [Run 3](../experiments/results/longmemeval_retraction.md) (2026-11-24): all seven rules held in 200/200 trials. Both linked (900/900) and unlinked (898/898) query results matched the never-written reference, and all four injected faults were detected. The rebuilt memories use extractive joins and declared sources. Run 1's reports are in `experiments/results/longmemeval_retraction_run1_superseded/`.

### Shared read traces (before run)

- The [before run](../experiments/results/audience_access_channel_run1_superseded/audience_access_channel.md) held rules 1–4 in 500/500 synthetic trials. The trace rule held in 0/500.

### LongMemEval v3 reviewed annotations

- The [reviewed annotations](../eval/longmemeval_knowledge_update_annotations_v3_reviewed.json) have 68 included questions, 45 current and five context. Eight of the original 11 former-evidence cases still require a turn that is superseded as the current value. Three proposed edges were removed from the update set: Silver eligibility vs Gold status, baseball counts from different windows, and Wednesday with Juan vs Thursday with Maria. The morning coffee update and required evidence now use the confirmation. The Apex update points to the explicit statement of the new current goal.
- The reviewed JSON preserves caution flags for ambiguous chronology, wording, and approximate answers. Use those flags when selecting detector controls or sensitivity cohorts. The [real-text cross-user dispute experiment](../experiments/results/longmemeval_cross_user_disputes.md) passed all six checks in 470/470 trials with staged speakers and exact text matching. Paraphrase equivalence remains open.

### Public project name (expanded check)

- The [expanded name check](public_name_review.md) identified another public agent context tool named MemVane and an existing registration for `memvane.com`. The GitHub repository, distribution, and primary command use ScopeSpool. The earlier `memvane` command remains an alias.

## 2026-11-25 Label review, v3 category approval and shared-read fix

### Label review

- The new [75-row filled AI audit](../experiments/results/label_review/longmemeval_ai_audit_2026-11-25.md) covers 70 unique questions and passes 5/5 repeat pairs. It agrees with 61 original categories and 64 earlier AI recommendations. Those are agreement checks, not human adjudication. The older `label_review/sheet_labeled.csv` remains a blank-category repeat export.
- The 44 `current`, 7 `previous`, 6 `both`, 2 `latest_event`, 5 `context`, and 6 `exclude` cohort has nine category changes from the original labels. On 2026-11-25, the project owner accepted all nine proposed decisions: `2133c1b5`, `50635ada`, `07741c45`, `9ea5eabc`, and `0977f2af` excluded; `5c40ec5b`, `cf22b7bf`, `26bdc477`, and `42ec0761` context. This is acceptance of proposals, not an independent human reannotation of all 70 questions. Other evidence flags remain provisional.
- The [ballot adjudication guide](longmemeval_adjudication.md) gives the command for comparing two independent ballots on the seven priority cases. The command validates citations and produces a worksheet with separate evidence and relation comparisons. Reviewers' decisions and coordinator adjudication are pending.

### LongMemEval v3

- The [superseded run 1](../experiments/results/longmemeval_v3_run1_superseded/longmemeval_v3.md) used 68 questions and 47 current-value questions. The [recorded run 2](../experiments/results/longmemeval_v3.md) used 68 questions and 45 current-value questions. All three controls held in run 2. Across the six two-piece questions in run 2, lexical first hit@10 stayed 1.000 when updates were applied, while all required@10 fell from 1.000 to 0.167. Treat each run as a result for its annotation snapshot and the whole-turn archive policy.
- A separate [AI-audited v3 revision](../eval/longmemeval_knowledge_update_annotations_v3_ai_audited_2026-11-25.json) implements the four newly proposed exclusions above and removes the unsupported shoe-rack supersession edge for `07741c44`, leaving seven of the original 11 older-required overlaps. Its 64 included sets and six exclusions passed conversion validation. The [category-approved snapshot](../eval/longmemeval_knowledge_update_annotations_v3_category_approved_2026-11-25.json) records the project owner's acceptance of the nine category choices without changing the underlying evidence and relation annotations. Those remain provisional; recorded earlier v3 results refer to a different annotation snapshot.
- The [category-approved v3 run](../experiments/results/longmemeval_v3_category_approved_2026-11-25.md) includes 64 questions: 44 current-value and seven older-required supersession cases. All three controls held. Applying supersession changed all-required@10 on current questions by 0.000 in both lexical and MiniLM retrieval; it reduced all-required@10 for older-required cases by 1.000 lexical and 0.857 MiniLM (paired p 0.016 and 0.031). Semantic minus lexical with updates kept was +0.031 over all 64 (p 0.625). This run used the cached MiniLM model through sentence-transformers 3.4.1. Earlier LongMemEval documentation cites 2.7.0, but the prior v3 runtime was not recorded, so cross-run version attribution is uncertain.
- The [category-approved detector baseline](../experiments/results/longmemeval_detector_baselines_category_approved_2026-11-25.md) covers 51 annotated update cases and 13 no-update cases. Both controls held; BM25 placed a true old turn among five candidates for 49/51 positive questions. At shipped thresholds, overlap recalled 0/44 current updates, ngram hash 11/44, and MiniLM 9/44. The latter two fired on 155/640 and 236/640 control turns; all three detectors failed the preset usability rule. The harness now probes the annotated confirmation turns for the coffee and Apex cases instead of earlier proposal turns and excludes those confirmations from control sampling, so the older detector report is not directly comparable. Update edges and required-evidence groups remain provisional.
- The [history retrieval pilot](../experiments/results/longmemeval_history_retrieval_pilot.md) passed all four controls. With supplied current intent and annotated update edges, lexical demotion lifted current RR@10 from 0.524 to 0.670 and preserved all-required@10 for seven of seven older-evidence questions. Whole-turn archiving preserved zero of seven in this cohort. The [independent review packet](longmemeval_evidence_review_packet.md) starts with those seven cases. It awaits reviewer ballots.
- The [paraphrase dispute pilot packet](longmemeval_paraphrase_review.md) has 48 draft pairs across 12 source families. Keep all variants from a family in one split. Human judgments and equivalence scoring are pending.

### Shared read traces (after run)

- Commit `f7427f1` made reads that supply `viewers` silent by default. The [after run](../experiments/results/audience_access_channel.md) passed all five rules in 500/500 trials, and the observer identified the topic in 0/500 default reads from either counters or prune outcomes. Explicit `record_access=True` still uses shared counters and affects shared pruning. The authenticated server offers silent reads.

### Public project name (exact-name check)

- A November 25 exact-name public software check found no other ScopeSpool repository or package in the checked GitHub, PyPI, npm, and crates.io results. RDAP returned no record for the seven checked domains. These findings are time-limited and are not trademark clearance; the [public name review](public_name_review.md) records links and scope.

## 2026-11-26 Private retention measurements and Stage C evidence

### Shared read traces (private retention)

- A named reader can opt into private retention through Python, the local CLI, or the authenticated Unix socket. The CLI can restore a pruned memory, which removes it from the reader's personal list. [Private retention contract](per_viewer_retention.md)
- Revision `8140298` passed all six private-retention checks on 500/500 seeds after both transaction splits. In the 256-memory timing fixture, both arms pruned 219 memories. The tracked reader retained 34 while the silent reader retained zero. All 160 private rows were removed on expiry cleanup. [Post-split verification](../experiments/results/private_retention_verification_post_split.md)
- The Python 3.9 store benchmark passed its availability, visibility, and retention gate on all 12 pairs. The 4,096-memory private arm had a median mixed-search p95 of 3.77 s with eight readers. Persistent term statistics are deferred pending the lean-scan comparison. [Scale benchmark](../experiments/results/private_retention_scale_py39.md) · [Index decision](term_statistics_index.md)
- The authenticated server completed 776/776 local socket requests across four paired repetitions, with exact shared outputs and the expected private list for every reader. At 1,024 memories and four clients, throughput spanned 21.45–23.30 concurrent searches/s with tracking and 21.79–22.23 with silent reads. [Socket measurement](../experiments/results/private_retention_socket.md)

### Stage C evidence

EverMemBench-Dynamic gives passage coordinates and SocialMemBench gives turn IDs and excerpts. The released GroupMemBench question records contain the question, answer, asker and question ID, so message-level recall there needs additional evidence labels. The survey also corrects the domain counts and error denominator for GroupMemBench, the SocialMemBench v2 scores, and the release licences. [Multi-user memory review](multi_user_memory_review.md)

## 2026-11-28 Engineering and Stage C follow-up

- Keyed claim replay now reads pads in batches. Prune detail reads split candidate JSON into bounded chunks. A lowered SQLite length-limit test and keyed equivalence cases cover the new paths. [Private retention engineering](per_viewer_retention.md)
- The published GroupMemBench questions do not supply supporting message IDs for message-level recall. [Evidence mapping gap](groupmembench_gap.md)
- The SocialMemBench question-text retrieval rule was approved before scoring. The separate departed-member probe passed 10/10 revocations with pre-departure and peer-access controls, and its keep-access fault failed all 10 revocations. [Preregistration](socialmembench_retrieval_preregistration.md)
- A physical-byte scan found an unkeyed retracted canary in the live WAL until a truncate checkpoint. The main database and API were clear immediately. A transient rollback journal contained the canary during a PERSIST-mode retraction transaction. [Physical scan](../experiments/results/physical_erasure.md)
- The default H1 JSON stays as the historical report. [Report decision](h1_report_decision.md)
- **Superseded (2026-12-17):** A Python 3.9 rerun should be stored under a separate name and compared field by field when its original bytes are available. Replaced by the recorded Python 3.9.6 rerun comparison in [H1 report decision](h1_report_decision.md#2026-12-17-python-39-rerun-comparison), where the recorded rule passes.
- The approved SocialMemBench retrieval run scored 1,031 questions across 43 networks, with all four controls passing. Lexical all-required@10 was 0.14355, with genuine session links 0.15131 and permuted links 0.14064. The network bootstrap intervals did not meet the preregistered link-benefit rule. [SocialMemBench result](../experiments/results/socialmembench_retrieval_2026-11-28.json)
- The measured store snapshot (`d8a515e7…`, before the later singleton prune fallback) passed four 4,096-memory/eight-reader retention pairs under both regular and free-threaded Python 3.14. Mixed throughput was about 11 searches/s with the regular build and 48–53 with free-threading on this host. A cached MiniLM run on that snapshot passed one pair at each size. [Free-threaded comparison](../experiments/results/private_retention_scale_py314t_4096_note.md) · [MiniLM scale](../experiments/results/private_retention_scale_minilm_py39_note.md)
- A two-process socket prototype reached 59–61 searches/s against 18–20 with one process in a single fixed-order run at 1,024 memories/eight readers. Every response and personal count matched. [Process benchmark](../experiments/results/private_retention_socket_processes.md)
- **Superseded (2026-12-06):** Token revocation still needs a shared store before a production multiprocess server. Replaced by the shared SQLite revocation and spawned process workers described in [process workers](process_workers.md).

## 2026-12-03 EverMemBench follow-up

- The [approved retrieval run](../experiments/results/evermembench_retrieval.md) completed all five projects, with 2,212 questions eligible for all-required@10 and 188 above the ten-entry cutoff. Canary, oracle and lexical shuffled controls passed. N-gram hybrid minus lexical all-required@10 was -0.019 (95% interval [-0.026, -0.013]); links changed it by +0.001 ([-0.002, +0.004]), with no clear effect under the fixed rule. These results measure cited-evidence retrieval, not answer correctness or semantic-model performance.
- The separate [n-gram shuffled control](../experiments/results/evermembench_ngram_negative.json) passed: all-required@10 0.0000 and coverage@10 0.00827 over 2,212 eligible questions. Retrieval runs now save completed topics with input and source identities, so matching checkpoints can be resumed. Unfinished topics must still be rerun after interruption.
- Two independent AI-agent ballots were completed for the 70-case evidence packet and 48-pair paraphrase packet. The evidence ballots agree on only four determinate cases and flag 66; an exact-agreement candidate excludes/unresolves the remainder. The paraphrase ballots agree on 44 relation labels and flag ten pairs. These are explicitly exploratory agent judgments, not human adjudication or validated ground truth. Original annotations and historical reports remain unchanged. See [evidence comparison](evidence_consensus_exploratory.md), [paraphrase comparison](paraphrase_agent_comparison.md), and [reproducible exploratory workflow](agent_consensus_exploratory_runbook.md).
- Exploratory lexical and MiniLM retrieval on the four-case evidence candidate passes its structural controls but is too small for detector claims or development/holdout tuning. The paraphrase exact-text diagnostic is pair-level only; it is not a full MemoryStore dispute experiment. See the machine-readable readiness and pilot reports in `experiments/results/longmemeval_agent_consensus_*` and `longmemeval_agent_reworded_disputes_ai_pilot.json`.

## 2026-12-06 MiniLM audience results (validated for publication 2026-12-13)

- The [full MiniLM audience run](../experiments/results/evermembench_audience_minilm.md) passed determinism and both audience-boundary rules for all 791 cross-group questions, with power 359/791 (45.4%) and visible-group all-required@10 0.05689. The [leak-fault run](../experiments/results/evermembench_audience_minilm_fault.md) detected the planted fault: noninterference failed in 791/791 and hidden exclusion in 693/791 (87.6%). The cohort and staged askers match across arms; inferred, undated membership and staged askers limit the claim to this benchmark setup.
- These reports retain the measured runner from `9ed2ee1` (script `bc38a3114597…`, store `dd592ed785db…`), before later query-prefix checkpoints and n-gram cache changes. Python 3.11.0 and cached MiniLM on CPU were used; full model/package/input/source fingerprints are in JSON. Publication validation reconstructed the summaries and decisions from digest-checked checkpoints, verified pinned input and original source hashes, matched rendered Markdown, and rechecked the cached model fingerprint. The original report bytes are preserved.

## 2026-12-14 Agent review follow-up

- A locally frozen formatting-only answer normalization admitted no additional cases. The exploratory cohort remains nine eligible and 61 unresolved, with six positives, three negatives and nine mapped families. The normalization rule was recorded before the run but was not committed before scoring. [Normalization report](consensus_normalization_2026-12-14.md)
- A duration-equivalence prototype passed 18 synthetic pairs. A separate 16-family synthetic probe returned four correct equivalences and 12 abstentions, while exact matching produced eight false disputes. The probe cases were authored with knowledge of the method's broad scope. [Synthetic probe](store_equivalence_holdout_2026-12-14.md)
- Two additional blinded AI-agent reviews considered 66 unresolved evidence cases under the frozen three-of-four complete-judgment rule. Five cases joined the four earlier agreements, leaving nine eligible and 61 unresolved. A conservative source-family map gives nine families; detector readiness remains below the documented cohort, class and family thresholds. These are exploratory AI judgments. [Readiness report](../experiments/results/longmemeval_agent_round2_readiness.json)
- A held-out MemoryStore experiment used 16 paraphrase pairs and staged reporters. On 11 determinate agent-agreed references, the scoped lexical method made four decisions, two of them correct, and abstained on seven; it recognized none of three equivalent pairs. Visibility and attribution checks passed on all 16 pairs. [Methods and limitations](paraphrase_sensitivity_2026-12-14.md)

## 2026-12-17 Process workers, crash recovery and review blinding

- Process workers now also accept an exact `NGramHashEmbedder`; threaded and process servers return identical IDs and scores. Killing a worker mid-write loses only the unacknowledged write, and the client must not blindly retry because the server has no idempotency key. See the worker-failure section of [process workers](process_workers.md).
- Schema version 9: a keyed retraction now commits the texts together with a record of the pads it owes, and the pads are destroyed afterwards, at the next open or at the next write. With recovery the crash test found no torn state in either journal mode; with recovery skipped it tore in 37 to 40 of 40 racy kills. A store with a current schema opens without the write lock, so a worker can start while another process holds it. See the "Encryption at rest" section of [channels and viewers](guide/channels_and_viewers.md#encryption-at-rest) and [process workers](process_workers.md).
- Single-process `serve` stops on SIGTERM like Ctrl-C and removes its socket.
- A [packet re-blinding tool](packet_reblinding.md) gives review items new random IDs, with the key kept outside the repo. It does not hide item text: all 48 paraphrase pairs appear verbatim, next to the AI-agent pilot labels, in a committed file, and all 70 evidence questions appear in other committed files. Reviewers should work without repository access. Running it for reviewers is the owner's job.
- A [draft design note](cross_key_conflicts.md) lists options for detecting conflicts between memories with different keys; no design is chosen.

## 2026-12-18 MiniLM run and keyed-write crash fix

- The project owner approved the [MiniLM retrieval pre-registration](evermembench_minilm_retrieval_preregistration.md) as drafted, with sentence-transformers 3.4.1. The smoke check passed all four controls (C3 coverage 0.026 against a 0.10 limit); the approved run started on 2026-12-18 with the same package versions and model hashes as the recorded MiniLM audience run.
- In WAL mode with a key file, a kill during the commit of `add_memory`, `add_message` or the embedding pass left a committed row without its pad in 55% to 77% of racy kills; rollback-journal mode never tore, and no call that had returned lost its write. [Keyed-write crash test](../tests/test_crash_keyed_writes.py)
- The owner chose the "pad first" fix: with a WAL key file, new pads are committed to the key file before the row, while the main write lock is held. The crash test then found no row without its pad on either Python version. A fault control that restores the single transaction tears again (30% to 75% of racy kills). A kill between the two commits can leave an unused pad, which is never reclaimed. A WAL main file with a rollback-journal key file is still unprotected. There is no schema change. [Pad-first tests](../tests/test_pad_first_writes.py)
- The approved MiniLM retrieval run finished on 2026-12-18, with all four controls passing. Under the pre-registered rule, the MiniLM hybrid showed no clear effect against lexical search (+0.005, interval -0.002 to +0.011). Links with MiniLM showed no clear effect (-0.001). Against the n-gram hybrid, MiniLM was classified as helps (+0.024, interval +0.016 to +0.031). The lexical and n-gram configurations reproduce the first run question for question. What these results mean for the design is the owner's call. [Report](../experiments/results/evermembench_retrieval_minilm.md) · [EverMemBench](evermembench.md#minilm-retrieval-run-2026-12-18)
- Five unclosed SQLite connections in three test files were closed; the full suite on Python 3.14 now reports no unclosed-database warnings.

## 2026-12-19 Review preparation

- The project owner froze the AI-agent ballot pilot. There will be no further AI-agent ballots or adjudication rounds, and no detector splitting or tuning on AI-agent labels. The unmerged branch `codex/scopespool-duration-adjudication`, which adds another AI-agent adjudication round, was not merged. Detector labels will come from the human review.
- The [evidence packet audit](evidence_packet_audit_2026-12-13.md), the [paraphrase packet audit](paraphrase_packet_audit_2026-12-13.md) and the [post-review runbook](longmemeval_postreview_runbook_2026-12-13.md) were merged from `codex/scopespool-review-prep`. Each now notes that reviewers receive [re-blinded packets](packet_reblinding.md), and that returned ballots are mapped back before the adjudication scripts run.
