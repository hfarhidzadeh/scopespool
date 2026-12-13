"""Compare one threaded server and two spawned workers with shared revocations.

All workers share one Unix listener and one WAL store. Revocation verification
uses the same durable SQLite authority in every arm. Repeated runs rotate the
four-arm order so each arm occupies every position across four repetitions.
Optional verification profiling measures token checks separately from sockets.
"""

import argparse
import hashlib
import json
import os
import platform
import select
import signal
import statistics
import subprocess
import sqlite3
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, closing
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from private_retention_scale import NOW, ROOT, MemoryStore, copy_database, scheduled_queries, seed_database  # noqa: E402
from private_retention_socket import metrics, request  # noqa: E402
from dynmemory.auth import TokenAuthority  # noqa: E402
from dynmemory.server import ScopeSpoolClient  # noqa: E402

MEMORIES = 1024
READERS = 8
SEARCHES_PER_READER = 12


@contextmanager
def running_pool(database, socket_path, secret_file, processes, revocations):
    command = [sys.executable, "-m", "dynmemory", "--db", str(database), "serve",
               "--socket", str(socket_path), "--secret-file", str(secret_file),
               "--workers", str(processes), "--revocations", str(revocations)]
    with subprocess.Popen(command, cwd=ROOT / "src", stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True) as process:
        try:
            ready, _, _ = select.select([process.stdout], [], [], 30)
            if not ready or not process.stdout.readline().startswith("Serving "):
                raise RuntimeError("server did not start")
            yield
        finally:
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
            try:
                process.communicate(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.communicate()
                raise RuntimeError("server did not stop")


def arm(root, template, secret_file, authority, processes, private):
    path = root / "store.db"
    copy_database(template, path)
    with closing(sqlite3.connect(path)) as connection:
        if connection.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
            raise RuntimeError("WAL mode unavailable")
    socket_path = root / "pool.sock"
    clients = [ScopeSpoolClient(socket_path, authority.issue(f"reader{i}"),
                                timeout=30) for i in range(READERS)]

    def read(index):
        options = {"record_private_access": True} if private else {}
        return [request(clients[index].search, query, limit=5, **options)
                for query in scheduled_queries(0, SEARCHES_PER_READER, index)]

    with running_pool(path, socket_path, secret_file, processes, authority.revocation_path):
        clients[0].search("warmup", limit=1)
        start = perf_counter()
        with ThreadPoolExecutor(READERS) as pool:
            per_reader = list(pool.map(read, range(READERS)))
        elapsed = perf_counter() - start
        with MemoryStore(path) as administrator:
            archived_ids = {item.memory.id for item in administrator.prune(as_of=NOW, dry_run=False)}
        retained = [request(client.list_retained_memories, limit=1000) for client in clients]
        revoked = authority.issue("reader0")
        probe = ScopeSpoolClient(socket_path, revoked, timeout=30)
        before = request(probe.search, "topic", limit=1)
        authority.revoke(revoked)
        denied = [request(probe.search, "topic", limit=1) for _ in range(READERS * 2)]
        revocation_ok = before.error is None and all(
            item.error == "RemoteError: authentication failed" for item in denied)
        survivor_ok = request(clients[0].search, "topic", limit=1).error is None
    searches = [item for reader in per_reader for item in reader]
    outcomes = [[sample.result for sample in reader] for reader in per_reader]
    observed = [sample.result for sample in retained]
    expected = []
    for reader in per_reader:
        expected.append(Counter(hit["memory"]["id"] for sample in reader
                                if sample.error is None for hit in sample.result
                                if hit["memory"]["id"] in archived_ids))
    retained_ok = all(item.error is None for item in retained)
    if retained_ok:
        for result, counts in zip(observed, expected):
            found = {row["memory"]["id"]: row["access_count"] for row in result}
            retained_ok &= found == (counts if private else {})
    return {
        "processes": processes, "private": private,
        "search": metrics(searches), "personal_list": metrics(retained),
        "elapsed_seconds": elapsed,
        "successful_searches_per_second": sum(s.error is None for s in searches) / elapsed,
        "archived": len(archived_ids),
        "retained_ok": retained_ok,
        "revocation_ok": revocation_ok, "survivor_ok": survivor_ok,
        "per_reader_search_results": outcomes,
    }


def run(smoke, repetition=0):
    with tempfile.TemporaryDirectory(prefix="ss-workers-", dir="/tmp") as temporary:
        root = Path(temporary)
        template = root / "template.db"
        seed_database(template, 256 if smoke else MEMORIES, READERS)
        secret = TokenAuthority.generate_secret()
        secret_file = root / "secret"
        with os.fdopen(os.open(secret_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as handle:
            handle.write(secret.hex())
        authority = TokenAuthority(secret, revocation_path=root / "revocations.db")
        arms = []
        order = [(False, 1), (False, 2), (True, 1), (True, 2)]
        offset = repetition % len(order)
        order = order[offset:] + order[:offset]
        for private, processes in order:
            arm_root = root / f"{processes}-{int(private)}"
            arm_root.mkdir()
            measured = arm(arm_root, template, secret_file, authority, processes, private)
            measured["repetition"] = repetition + 1
            arms.append(measured)
    references = {(mode, workers): next(a for a in arms if a["private"] == mode
                                       and a["processes"] == workers)
                  for mode in (False, True) for workers in (1, 2)}
    exact = all(references[False, 1]["per_reader_search_results"] == a["per_reader_search_results"]
                for a in arms)
    return arms, exact


def verification_profile(samples, repetitions):
    """Direct token verification only: no socket, store or search cost."""
    measurements = []
    with tempfile.TemporaryDirectory(prefix="ss-auth-", dir="/tmp") as directory:
        secret = TokenAuthority.generate_secret()
        authorities = {
            "memory": TokenAuthority(secret),
            "shared_sqlite": TokenAuthority(secret, revocation_path=Path(directory) / "revocations.db"),
        }
        token = authorities["memory"].issue("profile-reader")
        for repeat in range(repetitions):
            for readers in (1, READERS):
                order = list(authorities) if repeat % 2 == 0 else list(reversed(authorities))
                for mode in order:
                    authority = authorities[mode]
                    authority.verify(token)

                    def worker(_):
                        latencies = []
                        for _ in range(samples):
                            started = perf_counter()
                            if authority.verify(token) != "profile-reader":
                                raise RuntimeError("verification returned the wrong reader")
                            latencies.append(perf_counter() - started)
                        return latencies

                    started = perf_counter()
                    with ThreadPoolExecutor(readers) as pool:
                        durations = list(pool.map(worker, range(readers)))
                    elapsed = perf_counter() - started
                    latencies = sorted(value for row in durations for value in row)
                    measurements.append({
                        "repetition": repeat + 1, "mode": mode, "readers": readers,
                        "checks": len(latencies), "elapsed_seconds": elapsed,
                        "checks_per_second": len(latencies) / elapsed,
                        "mean_check_seconds": statistics.mean(latencies),
                        "p95_check_seconds": latencies[(95 * len(latencies) + 99) // 100 - 1],
                    })
    return {"samples_per_reader": samples, "measurements": measurements,
            "limitation": "Direct valid-token verification only. Latency includes scheduling under concurrency; it is not end-to-end request overhead."}


def summarise_arms(arms):
    summary = []
    for private in (False, True):
        for processes in (1, 2):
            matching = [a for a in arms if a["private"] == private and a["processes"] == processes]
            throughputs = [a["successful_searches_per_second"] for a in matching]
            summary.append({"private": private, "processes": processes,
                            "repetitions": len(matching),
                            "throughput_median": statistics.median(throughputs),
                            "throughput_min": min(throughputs), "throughput_max": max(throughputs)})
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument("--verification-samples", type=int, default=0,
                        help="direct verification checks per reader, in each repetition")
    args = parser.parse_args()
    if args.repetitions < 1 or args.verification_samples < 0:
        parser.error("repetitions must be positive and verification samples nonnegative")
    sources = ("src/dynmemory/store.py", "src/dynmemory/server.py", "src/dynmemory/auth.py",
               "src/dynmemory/cli.py", "experiments/private_retention_scale.py",
               "experiments/private_retention_socket.py",
               "experiments/private_retention_socket_processes.py")
    hashes = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in sources}
    started_utc = datetime.now(timezone.utc).isoformat()
    arms, exact_by_repetition = [], []
    for repetition in range(args.repetitions):
        print(f"Repetition {repetition + 1}/{args.repetitions}", file=sys.stderr, flush=True)
        measured, exact = run(args.smoke, repetition)
        arms.extend(measured)
        exact_by_repetition.append(exact)
    verification = (verification_profile(args.verification_samples, args.repetitions)
                    if args.verification_samples else None)
    exact = all(exact_by_repetition)
    if hashes != {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in sources}:
        raise RuntimeError("source changed during the benchmark")
    complete = all(a["search"]["attempts"] == a["search"]["successes"]
                   and a["personal_list"]["attempts"] == a["personal_list"]["successes"]
                   and a["retained_ok"] and a["revocation_ok"] and a["survivor_ok"] for a in arms)
    for item in arms:
        del item["per_reader_search_results"]
    report = {"smoke": args.smoke, "memories": 256 if args.smoke else MEMORIES,
              "readers": READERS, "searches_per_reader": SEARCHES_PER_READER,
              "python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
              "platform": platform.platform(), "cpu_count": os.cpu_count(),
              "started_utc": started_utc, "finished_utc": datetime.now(timezone.utc).isoformat(),
              "source_sha256": hashes, "exact_search_outputs": exact,
              "completed_without_errors": complete, "arms": arms,
              "repetitions": args.repetitions, "exact_outputs_by_repetition": exact_by_repetition,
              "arm_order": [[{"private": a["private"], "processes": a["processes"]}
                             for a in arms if a["repetition"] == repeat + 1]
                            for repeat in range(args.repetitions)],
              "summary": summarise_arms(arms), "verification_profile": verification,
              "limitation": "Cyclic arm order; each arm occupies every position in four repetitions. Shared-host measurements are not a throughput guarantee. Revocation applies at request admission; already admitted work may finish."}
    output = json.dumps(report, indent=2) + "\n"
    if args.output:
        args.output.write_text(output)
    else:
        print(output, end="")
    return 0 if exact and complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
