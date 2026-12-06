"""Profile lexical searches with eight simultaneous readers on the scale fixture."""

from __future__ import annotations

import argparse
import cProfile
import hashlib
import json
import platform
import pstats
import sqlite3
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from time import perf_counter, thread_time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from private_retention_scale import MemoryStore, ROOT, seed_database  # noqa: E402


def run(path: Path, readers: int, repetitions: int) -> dict:
    with MemoryStore(path) as store:
        audience = [store.for_viewers(f"reader{i}") for i in range(readers)]
        for reader in audience:
            reader.search("topic5", record_access=False)
        barrier = Barrier(readers)

        def worker(index: int) -> dict:
            profiler = cProfile.Profile()
            barrier.wait()
            wall_start, cpu_start = perf_counter(), thread_time()
            profiler.enable()
            try:
                counts = [len(audience[index].search(
                    f"topic{(index + turn * 5) % 32}", record_access=False
                )) for turn in range(repetitions)]
            finally:
                profiler.disable()
            functions = sorted(
                ((name[2], stats[0], stats[2], stats[3])
                 for name, stats in pstats.Stats(profiler).stats.items()),
                key=lambda row: row[2], reverse=True,
            )
            return {
                "results": counts,
                "wall_seconds": perf_counter() - wall_start,
                "thread_cpu_seconds": thread_time() - cpu_start,
                "top_self_time": functions[:12],
            }

        start = perf_counter()
        with ThreadPoolExecutor(max_workers=readers) as pool:
            results = list(pool.map(worker, range(readers)))
        return {"readers": readers, "searches_per_reader": repetitions,
                "elapsed_seconds": perf_counter() - start, "threads": results}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--searches", type=int, default=4)
    args = parser.parse_args()
    if args.searches < 1:
        parser.error("--searches must be positive")
    source = ROOT / "src/dynmemory/store.py"
    store_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    with tempfile.TemporaryDirectory(prefix="ss-profile-") as directory:
        database = Path(directory) / "fixture.db"
        seed_database(database, 4096, 8)
        measurements = [run(database, count, args.searches) for count in (1, 8)]
    if hashlib.sha256(source.read_bytes()).hexdigest() != store_hash:
        raise RuntimeError("store source changed during profiling")
    result = {"python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
              "gil_enabled": sys._is_gil_enabled() if hasattr(sys, "_is_gil_enabled") else None,
              "store_sha256": store_hash, "measurements": measurements}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    for row in measurements:
        cpu = sum(thread["thread_cpu_seconds"] for thread in row["threads"])
        print(f"{row['readers']} reader(s): {row['elapsed_seconds']:.3f}s wall, "
              f"{cpu:.3f}s summed thread CPU")
        for function, calls, own, total in row["threads"][0]["top_self_time"][:8]:
            print(f"  {function}: {calls} calls, {own:.3f}s own, {total:.3f}s total")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
