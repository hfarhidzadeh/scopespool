"""Compare one and two independent socket server processes on one WAL store.

Benchmark prototype only. Token revocation is local to each process, so this
configuration is not suitable for production authorization as it stands.
"""

import argparse
import hashlib
import json
import os
import platform
import sqlite3
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from private_retention_scale import NOW, ROOT, MemoryStore, copy_database, scheduled_queries, seed_database  # noqa: E402
from private_retention_socket import metrics, request, running_server  # noqa: E402
from dynmemory.auth import TokenAuthority  # noqa: E402
from dynmemory.server import ScopeSpoolClient  # noqa: E402

MEMORIES = 1024
READERS = 8
SEARCHES_PER_READER = 12


def arm(root, template, secret_file, authority, processes, private):
    path = root / "store.db"
    copy_database(template, path)
    with closing(sqlite3.connect(path)) as connection:
        if connection.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
            raise RuntimeError("WAL mode unavailable")
    sockets = [root / f"w{i}.sock" for i in range(processes)]
    clients = [ScopeSpoolClient(sockets[i % processes], authority.issue(f"reader{i}"),
                                timeout=30) for i in range(READERS)]

    def read(index):
        options = {"record_private_access": True} if private else {}
        return [request(clients[index].search, query, limit=5, **options)
                for query in scheduled_queries(0, SEARCHES_PER_READER, index)]

    with ExitStack() as servers:
        for socket in sockets:
            servers.enter_context(running_server(path, socket, secret_file))
        start = perf_counter()
        with ThreadPoolExecutor(READERS) as pool:
            per_reader = list(pool.map(read, range(READERS)))
        elapsed = perf_counter() - start
        with MemoryStore(path) as administrator:
            archived_ids = {item.memory.id for item in administrator.prune(as_of=NOW, dry_run=False)}
        retained = [request(client.list_retained_memories, limit=1000) for client in clients]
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
        "per_reader_search_results": outcomes,
    }


def run(smoke):
    with tempfile.TemporaryDirectory(prefix="ss-workers-", dir="/tmp") as temporary:
        root = Path(temporary)
        template = root / "template.db"
        seed_database(template, 256 if smoke else MEMORIES, READERS)
        secret = TokenAuthority.generate_secret()
        secret_file = root / "secret"
        with os.fdopen(os.open(secret_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as handle:
            handle.write(secret.hex())
        authority = TokenAuthority(secret)
        arms = []
        for private in (False, True):
            for processes in (1, 2):
                arm_root = root / f"{processes}-{int(private)}"
                arm_root.mkdir()
                arms.append(arm(arm_root, template, secret_file, authority, processes, private))
    references = {(mode, workers): next(a for a in arms if a["private"] == mode
                                       and a["processes"] == workers)
                  for mode in (False, True) for workers in (1, 2)}
    exact = all(references[False, 1]["per_reader_search_results"] == a["per_reader_search_results"]
                for a in arms)
    return arms, exact


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    sources = ("src/dynmemory/store.py", "src/dynmemory/server.py", "src/dynmemory/auth.py",
               "src/dynmemory/cli.py", "experiments/private_retention_scale.py",
               "experiments/private_retention_socket.py",
               "experiments/private_retention_socket_processes.py")
    hashes = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in sources}
    arms, exact = run(args.smoke)
    if hashes != {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in sources}:
        raise RuntimeError("source changed during the benchmark")
    complete = all(a["search"]["attempts"] == a["search"]["successes"]
                   and a["personal_list"]["attempts"] == a["personal_list"]["successes"]
                   and a["retained_ok"] for a in arms)
    for item in arms:
        del item["per_reader_search_results"]
    report = {"smoke": args.smoke, "memories": 256 if args.smoke else MEMORIES,
              "readers": READERS, "searches_per_reader": SEARCHES_PER_READER,
              "python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
              "source_sha256": hashes, "exact_search_outputs": exact,
              "completed_without_errors": complete, "arms": arms,
              "limitation": "Token revocations are process-local; worker processes do not share them."}
    output = json.dumps(report, indent=2) + "\n"
    if args.output:
        args.output.write_text(output)
    else:
        print(output, end="")
    return 0 if exact and complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
