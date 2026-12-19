# EverMemBench retrieval

**Status: approved run of the 2026-12-17 draft.**

Verdict: **A_hybrid_vs_lexical: no clear effect; C_hybrid_links_vs_hybrid: no clear effect; D_hybrid_vs_ngram_hybrid: helps**

| Control | Passed | Detail |
| --- | --- | --- |
| C0 canary | True | run here  |
| C1 oracle | True | 2212 eligible questions |
| C2 shuffled | True | all-required 0.000, coverage 0.007 over 2212 |
| C3 shuffled, MiniLM hybrid | True | all-required 0.000, coverage 0.008 over 2212 |

| Reading | Questions | Mean change | 95% interval | p | Holm p |
| --- | ---: | ---: | --- | ---: | ---: |
| A_hybrid_vs_lexical | 2212 | +0.005 | [-0.002, +0.011] | 0.2466 | 0.493 |
| C_hybrid_links_vs_hybrid | 2212 | -0.001 | [-0.004, +0.001] | 0.4531 | 0.493 |
| D_hybrid_vs_ngram_hybrid | 2212 | +0.024 | [+0.016, +0.031] | 0.0000 | 0.000 |

By cohort (all-required / coverage / RR per configuration):

| cohort | n | lexical | lexical+links | hybrid | hybrid+links | ngram |
| --- | ---: | --- | --- | --- | --- | --- |
| 1 | 11 | 1.000 / 1.000 / 0.864 | 1.000 / 1.000 / 0.808 | 1.000 / 1.000 / 0.736 | 1.000 / 1.000 / 0.841 | 0.818 / 0.818 / 0.598 |
| 2-3 | 167 | 0.287 / 0.500 / 0.535 | 0.293 / 0.521 / 0.553 | 0.359 / 0.573 / 0.599 | 0.359 / 0.575 / 0.619 | 0.156 / 0.404 / 0.467 |
| 4-10 | 2034 | 0.016 / 0.237 / 0.452 | 0.017 / 0.245 / 0.463 | 0.015 / 0.291 / 0.523 | 0.014 / 0.292 / 0.525 | 0.007 / 0.186 / 0.370 |
| >10 | 188 | - / 0.223 / 0.688 | - / 0.226 / 0.679 | - / 0.210 / 0.650 | - / 0.210 / 0.652 | - / 0.160 / 0.516 |

By type (all-required / coverage / RR per configuration):

| type | n | lexical | lexical+links | hybrid | hybrid+links | ngram |
| --- | ---: | --- | --- | --- | --- | --- |
| F_MH | 249 | 0.000 / 0.194 / 0.571 | 0.000 / 0.200 / 0.570 | 0.000 / 0.206 / 0.560 | 0.000 / 0.210 / 0.554 | 0.000 / 0.130 / 0.392 |
| F_SH | 213 | 0.180 / 0.542 / 0.827 | 0.190 / 0.555 / 0.830 | 0.185 / 0.557 / 0.813 | 0.171 / 0.554 / 0.818 | 0.118 / 0.462 / 0.751 |
| F_TP | 300 | 0.132 / 0.508 / 0.845 | 0.132 / 0.514 / 0.849 | 0.128 / 0.495 / 0.796 | 0.124 / 0.497 / 0.808 | 0.074 / 0.397 / 0.718 |
| MA_C | 402 | 0.005 / 0.096 / 0.179 | 0.002 / 0.097 / 0.184 | 0.007 / 0.157 / 0.277 | 0.007 / 0.156 / 0.281 | 0.002 / 0.089 / 0.180 |
| MA_P | 427 | 0.002 / 0.185 / 0.372 | 0.005 / 0.201 / 0.396 | 0.014 / 0.273 / 0.519 | 0.014 / 0.274 / 0.532 | 0.002 / 0.134 / 0.283 |
| MA_U | 268 | 0.004 / 0.297 / 0.676 | 0.000 / 0.301 / 0.690 | 0.000 / 0.375 / 0.767 | 0.000 / 0.369 / 0.763 | 0.000 / 0.220 / 0.516 |
| P_Skill | 169 | 0.012 / 0.195 / 0.330 | 0.012 / 0.201 / 0.327 | 0.030 / 0.306 / 0.421 | 0.030 / 0.311 / 0.409 | 0.006 / 0.160 / 0.273 |
| P_Style | 176 | 0.074 / 0.325 / 0.475 | 0.080 / 0.349 / 0.509 | 0.085 / 0.367 / 0.541 | 0.091 / 0.368 / 0.546 | 0.023 / 0.233 / 0.346 |
| P_Title | 196 | 0.015 / 0.079 / 0.126 | 0.015 / 0.081 / 0.123 | 0.015 / 0.122 / 0.193 | 0.015 / 0.123 / 0.197 | 0.000 / 0.076 / 0.117 |

By span (all-required / coverage / RR per configuration):

| span | n | lexical | lexical+links | hybrid | hybrid+links | ngram |
| --- | ---: | --- | --- | --- | --- | --- |
| cross_group | 791 | 0.002 / 0.232 / 0.543 | 0.002 / 0.234 / 0.545 | 0.002 / 0.254 / 0.573 | 0.000 / 0.258 / 0.575 | 0.000 / 0.169 / 0.423 |
| single_group | 1609 | 0.057 / 0.271 / 0.446 | 0.059 / 0.282 / 0.459 | 0.064 / 0.334 / 0.523 | 0.062 / 0.333 / 0.527 | 0.032 / 0.218 / 0.373 |

Dataset EverMind-AI/EverMemBench-Dynamic at `a6b210a32248e841967b7b64a64281d2ff3f669d`; hybrid `minilm`; Python 3.11.0. Draft dated 2026-11-26; see the script's docstring.
MiniLM draft dated 2026-12-17; see MINILM_RULE in the script. Model `sentence-transformers:sentence-transformers/all-MiniLM-L6-v2` (min_similarity 0.3), weights `f8770195e709`, tokenizer `6b26f2fee07b`, config `a9499d7c590b`, packages {'sentence-transformers': '3.4.1', 'transformers': '4.46.3', 'torch': '2.2.2', 'numpy': '1.26.4'}, device cpu, max_seq_length 256; elapsed 20209 s.
