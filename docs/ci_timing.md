# Python test suite timing

The hosted CI run on commit `8967216` passed. The Python 3.14 `Run core tests` step lasted 3 minutes 30 seconds, from 20:41:40 to 20:45:10 UTC on 2026-11-27. Python 3.9 lasted 2 minutes 23 seconds. The workflow's job limit is 15 minutes. [Hosted run](https://github.com/hfarhidzadeh/scopespool/actions/runs/46065349918)

The current hosted test step fits within its limit. A local Python 3.14 timing run was interrupted because a five-topic EverMemBench experiment was using the same host. Its partially observed durations would mix test cost with competing CPU load. Keep the current CI test command until a representative run identifies a specific slow test or the hosted duration approaches its limit. Preserve the complete suite if future work splits it into jobs.
