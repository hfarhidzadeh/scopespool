# EverMemBench retrieval

**Status: approved run of the 2026-11-26 draft.**

Verdict: **A_hybrid_vs_lexical: hurts; B_links_vs_none: no clear effect**

| Control | Passed | Detail |
| --- | --- | --- |
| C0 canary | True | run here  |
| C1 oracle | True | 2212 eligible questions |
| C2 shuffled | True | all-required 0.000, coverage 0.007 over 2212 |

| Reading | Questions | Mean change | 95% interval | p | Holm p |
| --- | ---: | ---: | --- | ---: | ---: |
| A_hybrid_vs_lexical | 2212 | -0.019 | [-0.026, -0.013] | 0.0000 | 0.000 |
| B_links_vs_none | 2212 | +0.001 | [-0.002, +0.004] | 0.7905 | 0.791 |

By cohort (all-required / coverage / RR per configuration):

| cohort | n | lexical | lexical+links | hybrid | hybrid+links |
| --- | ---: | --- | --- | --- | --- |
| 1 | 11 | 1.000 / 1.000 / 0.864 | 1.000 / 1.000 / 0.808 | 0.818 / 0.818 / 0.598 | 0.818 / 0.818 / 0.659 |
| 2-3 | 167 | 0.287 / 0.500 / 0.535 | 0.293 / 0.521 / 0.553 | 0.156 / 0.404 / 0.467 | 0.168 / 0.414 / 0.483 |
| 4-10 | 2034 | 0.016 / 0.237 / 0.452 | 0.017 / 0.245 / 0.463 | 0.007 / 0.186 / 0.370 | 0.006 / 0.191 / 0.374 |
| >10 | 188 | - / 0.223 / 0.688 | - / 0.226 / 0.679 | - / 0.160 / 0.516 | - / 0.167 / 0.510 |

By type (all-required / coverage / RR per configuration):

| type | n | lexical | lexical+links | hybrid | hybrid+links |
| --- | ---: | --- | --- | --- | --- |
| F_MH | 249 | 0.000 / 0.194 / 0.571 | 0.000 / 0.200 / 0.570 | 0.000 / 0.130 / 0.392 | 0.000 / 0.135 / 0.390 |
| F_SH | 213 | 0.180 / 0.542 / 0.827 | 0.190 / 0.555 / 0.830 | 0.118 / 0.462 / 0.751 | 0.109 / 0.470 / 0.764 |
| F_TP | 300 | 0.132 / 0.508 / 0.845 | 0.132 / 0.514 / 0.849 | 0.074 / 0.397 / 0.718 | 0.079 / 0.408 / 0.728 |
| MA_C | 402 | 0.005 / 0.096 / 0.179 | 0.002 / 0.097 / 0.184 | 0.002 / 0.089 / 0.180 | 0.002 / 0.090 / 0.183 |
| MA_P | 427 | 0.002 / 0.185 / 0.372 | 0.005 / 0.201 / 0.396 | 0.002 / 0.134 / 0.283 | 0.002 / 0.144 / 0.291 |
| MA_U | 268 | 0.004 / 0.297 / 0.676 | 0.000 / 0.301 / 0.690 | 0.000 / 0.220 / 0.516 | 0.000 / 0.228 / 0.511 |
| P_Skill | 169 | 0.012 / 0.195 / 0.330 | 0.012 / 0.201 / 0.327 | 0.006 / 0.160 / 0.273 | 0.006 / 0.159 / 0.270 |
| P_Style | 176 | 0.074 / 0.325 / 0.475 | 0.080 / 0.349 / 0.509 | 0.023 / 0.233 / 0.346 | 0.023 / 0.235 / 0.361 |
| P_Title | 196 | 0.015 / 0.079 / 0.126 | 0.015 / 0.081 / 0.123 | 0.000 / 0.076 / 0.117 | 0.000 / 0.075 / 0.116 |

By span (all-required / coverage / RR per configuration):

| span | n | lexical | lexical+links | hybrid | hybrid+links |
| --- | ---: | --- | --- | --- | --- |
| cross_group | 791 | 0.002 / 0.232 / 0.543 | 0.002 / 0.234 / 0.545 | 0.000 / 0.169 / 0.423 | 0.000 / 0.175 / 0.422 |
| single_group | 1609 | 0.057 / 0.271 / 0.446 | 0.059 / 0.282 / 0.459 | 0.032 / 0.218 / 0.373 | 0.031 / 0.223 / 0.380 |

Dataset EverMind-AI/EverMemBench-Dynamic at `a6b210a32248e841967b7b64a64281d2ff3f669d`; hybrid `ngram`; Python 3.9.6. Draft dated 2026-11-26; see the script's docstring.
