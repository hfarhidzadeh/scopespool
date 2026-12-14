# LongMemEval knowledge updates, version 3 (provisional)

Real LongMemEval text; no LLM. 4 questions annotated for required evidence and supersession; semantic backend: sentence-transformers.
Annotations are provisional; see the selected file's review metadata for category decisions. Required-evidence groups and update relations remain partly AI-derived. Not comparable with versions 1 and 2.
Annotations: `data/review_2026-12-13/evidence/ai_consensus_candidate.json`. Data sha256 d6f21ea9d60a0d56; annotations sha256 f4dbaf88f6dec2b7.
See the docstring of `experiments/longmemeval_v3.py` for the design and decision rule.

## Controls

- C1 (no supersession edge: applying updates changes nothing): True
- C2 (archiving every required turn takes all required@10 to 0): True
- C3 (archiving random non-required turns moves the mean by less than 0.02): True (shift: lexical 0.0000, semantic 0.0000)

**Verdict: lexical: applying supersession, current-value questions: no clear effect; questions that need the old evidence: no clear effect; semantic: applying supersession, current-value questions: no clear effect; questions that need the old evidence: no clear effect; semantic vs lexical: no clear effect**

## Readings (change in all required@10)

- A. Applying supersession to the 1 current-value questions, lexical: +0.000 (95% +0.000 to +0.000, p 1.000; 0 better, 0 worse, 1 same, n 1)
- A. Same, semantic: +0.000 (95% +0.000 to +0.000, p 1.000; 0 better, 0 worse, 1 same, n 1)
- A' (not in the verdict), reciprocal rank on the current-value questions: lexical +0.000 (95% +0.000 to +0.000, p 1.000; 0 better, 0 worse, 1 same, n 1); semantic +0.000 (95% +0.000 to +0.000, p 1.000; 0 better, 0 worse, 1 same, n 1)
- A' (not in the verdict), stale-first on the current-value questions: lexical -; semantic -
- B. Applying supersession to the 1 questions that need the old evidence, lexical: -1.000 (95% -1.000 to -1.000, p 1.000; 0 better, 1 worse, 0 same, n 1)
- B. Same, semantic: -1.000 (95% -1.000 to -1.000, p 1.000; 0 better, 1 worse, 0 same, n 1)
- C. Semantic minus lexical, updates kept, all 4 questions: +0.250 (95% +0.000 to +0.750, p 1.000; 1 better, 0 worse, 3 same, n 4)
- C. Same, the 1 questions needing two pieces: +0.000 (95% +0.000 to +0.000, p 1.000; 0 better, 0 worse, 1 same, n 1)

## Cohorts (depth 10)

| Configuration | Cohort | n | first hit@10 | all required@10 | group coverage | RR | stale first |
| --- | --- | --- | --- | --- | --- | --- | --- |
| lexical/kept | current | 1 | 0.000 | 0.000 | 0.000 | 0.000 | - |
| lexical/kept | both | 1 | 1.000 | 1.000 | 1.000 | 0.500 | - |
| lexical/kept | latest_event | 1 | 1.000 | 1.000 | 1.000 | 1.000 | - |
| lexical/kept | context | 1 | 1.000 | 1.000 | 1.000 | 0.500 | - |
| lexical/kept | all | 4 | 0.750 | 0.750 | 0.750 | 0.500 | - |
| lexical/applied | current | 1 | 0.000 | 0.000 | 0.000 | 0.000 | - |
| lexical/applied | both | 1 | 1.000 | 0.000 | 0.500 | 0.500 | - |
| lexical/applied | latest_event | 1 | 1.000 | 1.000 | 1.000 | 1.000 | - |
| lexical/applied | context | 1 | 1.000 | 1.000 | 1.000 | 0.500 | - |
| lexical/applied | all | 4 | 0.750 | 0.500 | 0.625 | 0.500 | - |
| semantic/kept | current | 1 | 1.000 | 1.000 | 1.000 | 0.200 | - |
| semantic/kept | both | 1 | 1.000 | 1.000 | 1.000 | 0.333 | - |
| semantic/kept | latest_event | 1 | 1.000 | 1.000 | 1.000 | 0.500 | - |
| semantic/kept | context | 1 | 1.000 | 1.000 | 1.000 | 0.333 | - |
| semantic/kept | all | 4 | 1.000 | 1.000 | 1.000 | 0.342 | - |
| semantic/applied | current | 1 | 1.000 | 1.000 | 1.000 | 0.200 | - |
| semantic/applied | both | 1 | 1.000 | 0.000 | 0.500 | 0.250 | - |
| semantic/applied | latest_event | 1 | 1.000 | 1.000 | 1.000 | 0.500 | - |
| semantic/applied | context | 1 | 1.000 | 1.000 | 1.000 | 0.333 | - |
| semantic/applied | all | 4 | 1.000 | 0.750 | 0.875 | 0.321 | - |

## Sensitivity: the five originally disputed IDs omitted (4 questions)

- A, lexical: +0.000 (95% +0.000 to +0.000, p 1.000; 0 better, 0 worse, 1 same, n 1); semantic: +0.000 (95% +0.000 to +0.000, p 1.000; 0 better, 0 worse, 1 same, n 1)
- B, lexical: -1.000 (95% -1.000 to -1.000, p 1.000; 0 better, 1 worse, 0 same, n 1); semantic: -1.000 (95% -1.000 to -1.000, p 1.000; 0 better, 1 worse, 0 same, n 1)
- C: +0.250 (95% +0.000 to +0.750, p 1.000; 1 better, 0 worse, 3 same, n 4)

Limits: the annotations are provisional and only 1 questions need two pieces of evidence; links are session links only; updates are an oracle (perfect detection), so the applied configuration shows the best case and the harm of archiving needed evidence, not what a detector would do. The whole-turn archive policy is an experimental intervention.
