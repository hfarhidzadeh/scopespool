# Free-threaded Python 3.14 scale run

The [scale report](private_retention_scale_py314t_4096.md) records four matched silent/private pairs at 4,096 memories and eight readers. All four pairs passed the existing correctness, availability, and private-retention gate. Python 3.14.10 was a free-threaded build, and `sys._is_gil_enabled()` returned false after importing the store and SQLite. The run took 77.3 seconds.

| Mode | Mixed searches/s, median | Mixed successful p95, median |
| --- | ---: | ---: |
| Silent | 53.22 | 219 ms |
| Private | 48.30 | 291 ms |

The [matched regular Python 3.14.8 run](private_retention_scale_py314_matched_4096.md) used the exact same store hash `d8a515e7…`, fixture sizes, four repetitions, queries, arms and gate. It passed all four pairs. Its median mixed throughput was 10.62 silent and 10.72 private searches/s, with p95 latencies of 1,387 and 1,489 ms. The free-threaded run handled about five times as many searches per second in this concurrent phase and had lower mixed p95. It used Python 3.14.10 versus 3.14.8 in the regular run, so the interpreter builds differ in their patch version as well as GIL mode. The alternating arms control mode order within each run. These results measure the potential of a free-threaded runtime for this workload, without changing the production Python support contract.
