# SocialMemBench evidence retrieval proposal

Drafted November 28, 2026, before any question text retrieval run.

## Data and unit of analysis

Use the four pinned SocialMemBench files and the existing loader. Each of the 43 networks is a separate corpus. The 1,031 released questions retain their original wording and their cited `turn_id` anchors. A cited turn counts once even if several excerpts cite it. Use all questions with one to ten distinct anchors for all required at 10. Report questions with more than ten anchors separately. The loader's prior token only control must pass on the same pinned source files and current code.

## Arms

Search every network with its original question text at depth ten. Compare lexical ranking with no links against lexical ranking with the loader's within session `related_to` links. Keep the original turn text, speaker, session and creation order fixed. Disable access counting. The permuted link control shuffles the destinations of within session links using a recorded seed, preserves the number of links, and rejects self links and links that cross sessions. Record the seed and the actual link mapping digest. The answer and evidence excerpts are excluded from the query.

For a question, all required at ten holds when each distinct anchored turn appears in the first ten returned turn IDs. Also report anchor coverage at ten, first anchor reciprocal rank, and scores by question type Q1–Q9 and single versus multiple session anchors. Keep the 7 released rows with `qc_phase2_grounded = false` in a separate sensitivity table as well as the full cohort.

## Controls and decision rule

- The pinned files and loader control pass, and every scored anchor names a loaded turn in the same network.
- An oracle list containing every distinct anchor reaches all required at ten for every eligible question.
- For an unrelated network permutation, all required at ten is zero because its turn IDs cannot match the question's anchors. This guards the scoring join.
- The link permutation must alter at least one top ten ranking among questions whose lexical search retrieves a linked message. If it does not, the link comparison is inconclusive.

Estimate paired differences in all required at ten for links versus no links and genuine versus permuted links. Use 10,000 bootstrap resamples of networks, retaining all questions from one network in each resample, and report the 95% percentile interval. A link benefit is supported only if both paired intervals are above zero and all controls pass. An interval entirely below zero for either comparison indicates harm. All other outcomes have no clear link benefit. Report the unlinked lexical baseline regardless of the link verdict. The controls and thresholds stay fixed before inspecting results.

This measures whether question text ranks cited turns. A cited excerpt may be short or ambiguous, and some released speaker labels disagree with the turn. The anchors remain the scoring identifiers. The benchmark's Q9 questions ask about people who departed; they provide no access revocation event for this retrieval comparison. [SocialMemBench release](https://huggingface.co/datasets/qunlexie/SocialMemBench)

## Approval record

The project owner approved the fixed rule above on November 28, 2026, before the first question text retrieval run. This file's SHA-256 is recorded in the run report.
