"""Synthetic benchmark: no runtime provider, network, profiles, or live databases.

Run with an isolated HOME/HERMES_HOME/TMPDIR and PYTHONPATH pointing at source.
JSON timings are observations on this run, not before/after improvement claims.
"""
from concurrent.futures import ProcessPoolExecutor
import argparse
import json
import multiprocessing
from pathlib import Path
import platform
import sqlite3
import tempfile
from time import perf_counter

from mann_memory.database import DatabaseMixin
from mann_memory.portability import PortabilityMixin
from mann_memory.permissions import AccessPolicy
from mann_memory._legacy import _Store as LegacyStore


class Store(PortabilityMixin, DatabaseMixin, LegacyStore):
    pass


def maintenance(args):
    path, rounds = args
    store = Store(Path(path))
    start = perf_counter()
    for _ in range(rounds):
        store.rebuild_fts()
    return perf_counter() - start


def run(rows=1000):
    results = {"synthetic": True, "rows": rows, "python": platform.python_version(), "sqlite": sqlite3.sqlite_version, "seconds": {}}
    with tempfile.TemporaryDirectory(prefix="mann-benchmark-") as directory:
        root = Path(directory)
        store = Store(root / "source.sqlite3")
        start = perf_counter()
        # Bulk deterministic fixtures isolate read/transfer costs from per-write
        # open/fsync overhead; they use exactly the baseline native schema.
        with store._connect() as conn:
            for number in range(rows):
                conn.execute("INSERT INTO memories(id,namespace,memory_type,content,source,created_at,updated_at) VALUES(?,?,'fact',?,'synthetic','2026-01-01','2026-01-01')", (f"sample_{number:08}", "alpha", f"telescope observation number {number} quadrant {number % 17}"))
            store._rebuild_fts_locked(conn)
        results["seconds"]["fixture_insert_and_fts"] = perf_counter() - start
        start = perf_counter()
        for _ in range(100):
            assert store.search_memories("telescope quadrant", namespace="alpha")
        results["seconds"]["fts_100_queries"] = perf_counter() - start
        start = perf_counter()
        for number in range(100):
            assert store.get_memory(f"sample_{number % rows:08}")
        results["seconds"]["lookup_100_queries"] = perf_counter() - start
        policy = AccessPolicy(namespace="alpha", transfer_root=root)
        results["transfer_mode"] = "ordinary_namespace_policy"
        export = root / "export.jsonl"
        start = perf_counter()
        exported = store.export_jsonl(str(export), "alpha", policy=policy)
        results["seconds"]["export_jsonl"] = perf_counter() - start
        target = Store(root / "target.sqlite3")
        start = perf_counter()
        preview = target.import_jsonl(str(export), policy=policy)
        results["seconds"]["import_dry_run"] = perf_counter() - start
        start = perf_counter()
        imported = target.import_jsonl(str(export), dry_run=False, policy=policy)
        results["seconds"]["import_apply"] = perf_counter() - start
        start = perf_counter()
        snapshot = store.backup_sqlite(str(root / "scoped.sqlite3"), policy=policy)
        results["seconds"]["scoped_sqlite_backup"] = perf_counter() - start
        results["scoped_backup_rows"] = snapshot["table_counts"]["memories"]
        start = perf_counter()
        with ProcessPoolExecutor(max_workers=3, mp_context=multiprocessing.get_context("spawn")) as pool:
            workers = list(pool.map(maintenance, [(str(store.db_path), 3)] * 3))
        results["seconds"]["concurrent_3_process_9_rebuilds_wall"] = perf_counter() - start
        results["maintenance_worker_seconds"] = workers
        results["export_bytes"] = export.stat().st_size
        results["export_records"] = exported["records"]
        results["preview_records"] = preview["stats"]["seen"]
        results["imported_records"] = imported["stats"]["inserted"]
        results["integrity_ok"] = store.database_integrity()["ok"] and target.database_integrity()["ok"]
        assert results["integrity_ok"] and results["imported_records"] == rows
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=1000)
    args = parser.parse_args()
    if not 100 <= args.rows <= 200000:
        parser.error("rows must be between 100 and 200000")
    print(json.dumps(run(args.rows), indent=2, sort_keys=True))
