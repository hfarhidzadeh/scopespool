# MiniLM scale measurement

The [report](private_retention_scale_minilm_py39.md) uses the existing matched scale workload with the cached `sentence-transformers/all-MiniLM-L6-v2` model. It ran one paired repetition at each fixed size on Python 3.9.6, SQLite 3.39.5 and store hash `d8a515e7…`. All three pairs passed the existing correctness, availability and private-retention gate. The run took 179.2 seconds. Sentence-transformers 2.7.0 ran from the cached environment with `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `TOKENIZERS_PARALLELISM=false` and `OMP_NUM_THREADS=1`.

| Memories / readers | Silent mixed searches/s | Private mixed searches/s | Silent / private mixed p95 |
| --- | ---: | ---: | ---: |
| 256 / 2 | 37.57 | 42.77 | 155 / 70 ms |
| 1,024 / 4 | 13.11 | 11.78 | 637 / 546 ms |
| 4,096 / 8 | 2.99 | 2.21 | 4,470 / 7,077 ms |

The fixture is seeded without vectors. Each arm embeds the fixture on its first observer read, before timed searches. The timed phase includes query embedding and hybrid ranking. One pair per size establishes the gate behavior and a local timing sample. Repeat the fixed four-pair workload on a quiet host for a stable performance comparison; the historical lexical and n-gram reports use earlier store revisions.

Reproduce with the cached model and `HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=1 python -I experiments/private_retention_scale.py --embedder minilm --repetitions 1 --output /tmp/private_retention_scale_minilm`.
