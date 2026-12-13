# Current-store search profile

Profiled 32 searches per reader over the 4,096-memory fixture, using all 32 lexical topic terms once per reader. The eight-reader run makes 256 searches. This profiles the direct store path inside one process; it does not instrument socket workers and excludes token verification. cProfile changes timings, and attributed wall time can include scheduling waits.

| Readers | Searches | Wall seconds | Summed thread CPU seconds |
| ---: | ---: | ---: | ---: |
| 1 | 32 | 1.559 | 1.371 |
| 8 | 256 | 32.065 | 42.223 |

For the single reader, lexical scoring accumulated 0.882 s, about 56.6% of the 1.559 s measured wall interval. It remains a candidate for optimization. This is a scoring-share observation; the profiler does not record uninstrumented serial p95.

In the eight-reader run, the first reader accumulated 27.866 s in SQLite `fetchall` and 1.873 s in lexical scoring. That attribution includes scheduling waits and cannot distinguish SQLite work, GIL handoffs and operating-system scheduling. The [repeated socket benchmark](private_retention_shared_workers_repeated_2026-12-13.md) separately shows a two-worker improvement at 1,024 memories, with shared revocation active. Its different size and lack of profiling prevent combining the timings into a causal decomposition.

## First-reader function samples

### 1 reader(s)

| Function | Calls | Self seconds | Cumulative seconds |
| --- | ---: | ---: | ---: |
| `_lexical_scores` | 32 | 0.352 | 0.882 |
| `<method 'findall' of 're.Pattern' objects>` | 120992 | 0.236 | 0.236 |
| `<method 'fetchall' of 'sqlite3.Cursor' objects>` | 64 | 0.217 | 0.217 |
| `<dictcomp>` | 32 | 0.124 | 0.196 |
| `<method 'get' of 'dict' objects>` | 1097544 | 0.111 | 0.111 |
| `<method 'execute' of 'sqlite3.Connection' objects>` | 320 | 0.110 | 0.110 |
| `<dictcomp>` | 32 | 0.099 | 0.404 |
| `<method 'format' of 'str' objects>` | 121664 | 0.053 | 0.053 |

### 8 reader(s)

| Function | Calls | Self seconds | Cumulative seconds |
| --- | ---: | ---: | ---: |
| `<method 'fetchall' of 'sqlite3.Cursor' objects>` | 64 | 27.866 | 27.866 |
| `_lexical_scores` | 32 | 0.912 | 1.873 |
| `<method 'execute' of 'sqlite3.Connection' objects>` | 320 | 0.910 | 0.910 |
| `<genexpr>` | 352 | 0.543 | 0.543 |
| `<dictcomp>` | 32 | 0.346 | 0.799 |
| `<method 'findall' of 're.Pattern' objects>` | 120992 | 0.320 | 0.320 |
| `<dictcomp>` | 32 | 0.264 | 0.354 |
| `<method 'get' of 'dict' objects>` | 1097544 | 0.142 | 0.142 |

## Reproduction

Python 3.9.6; SQLite 3.39.5. Store hash `dd592ed785db8a06598c7a9500ce5ea3dd453429450a698d84ff8453c803d9b6`. Profiler source hash `a5a1e27353f5d9090c0587cc4e5f97ac98e27cb2efd5027a73a0bf2448d7c357`. Other task agents paused heavy checks for this run; uncontrolled host activity remains possible.

```bash
python3 -I experiments/profile_concurrent_search.py --searches 32 \
  --output experiments/results/private_retention_search_profile_py39_2026-12-13.json
```

[Raw per-thread measurements](private_retention_search_profile_py39_2026-12-13.json).
