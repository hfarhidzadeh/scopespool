# EverMemBench audience noninterference

Projects 01, 02, 03, 04, 05; 791 cross-group questions (0 skipped, no eligible asker); seed 0; hybrid search (lexical + SentenceTransformerEmbedder, all-MiniLM-L6-v2, min_similarity 0.3 `sentence-transformers:sentence-transformers/all-MiniLM-L6-v2`), limit 10; injected fault: leak.
See the docstring of `experiments/evermembench_audience.py` for the design and rules.

Verdict: **leak (rules 3, 4 failed, first failing question F_SH_Top01_011)**

| Rule | Check | Held | Needed |
| --- | --- | --- | --- |
| 1 | Determinism (project 01 processed twice) | yes | equal |
| 2 | Power: POWER ranks hidden cited evidence in its top 10 | 359 of 791 (45.4%) | at least 25% |
| 3 | Noninterference: FULL equals VISIBLE | 0 of 791 (0.0%) | every question |
| 4 | No hidden-group message in FULL's top 10 | 98 of 791 (12.4%) | every question |

All-required@10 over the cited groups the asker can see: 0.042.

| Project | Questions | Skipped | Distinct askers |
| --- | ---: | ---: | ---: |
| 01 | 165 | 0 | 28 |
| 02 | 163 | 0 | 14 |
| 03 | 86 | 0 | 28 |
| 04 | 200 | 0 | 20 |
| 05 | 177 | 0 | 35 |

Fault validation: rule 3 failed in 791 of 791 (100.0%), rule 4 in 693 of 791 (87.6%); needed at least 25% each: detected.

Limits: the asker is staged, membership is inferred from who posted and is not dated, there is no roster, and group names only mean something within a project.

Python 3.11.0; sources: script `bc38a3114597`, store `dd592ed785db`, loader `0193ed7f96ef`, embeddings `42451b477c47`, evaluation `eae4b0478c5d`.
