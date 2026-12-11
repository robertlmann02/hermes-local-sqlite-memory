"""Synthetic database tests; never open runtime profile databases."""
import concurrent.futures
import multiprocessing
from pathlib import Path
import sqlite3

import pytest
from mann_memory.database import DatabaseMixin
from mann_memory._legacy import _Store as LegacyStore


class Store(DatabaseMixin, LegacyStore):
    pass


def _process_write(args):
    path, number = args
    store = Store(Path(path))
    store.add_memory(f"process record {number}", namespace="alpha")
    store.rebuild_fts()
    return True


def test_connection_context_closes_and_rolls_back(tmp_path):
    store = Store(tmp_path / "db.sqlite3")
    with store._connect() as conn:
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 30000
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1")
    with pytest.raises(RuntimeError):
        with store._connect() as tx:
            tx.execute("DELETE FROM workspaces")
            raise RuntimeError("abort")
    with store._connect() as check:
        assert check.execute("SELECT count(*) FROM workspaces").fetchone()[0] == 1


def test_schema_additive_idempotent_and_permissions(tmp_path):
    parent_mode = tmp_path.stat().st_mode
    legacy = LegacyStore(tmp_path / "db.sqlite3")
    row = legacy.add_memory("stable identifier", namespace="alpha")
    del legacy
    store = Store(tmp_path / "db.sqlite3")
    assert store.get_memory(row["id"])["content"] == "stable identifier"
    assert len(store.schema_migrations()) == 1
    assert Store(store.db_path).database_integrity()["ok"]
    assert tmp_path.stat().st_mode == parent_mode
    assert store.db_path.stat().st_mode & 0o777 == 0o600
    with store._connect() as conn:
        conn.execute("INSERT INTO turns(id,namespace,created_at) VALUES('test','alpha','now')")
        for suffix in ("-wal", "-shm"):
            file = Path(str(store.db_path) + suffix)
            if file.exists():
                assert file.stat().st_mode & 0o777 == 0o600


def test_atomic_schema_script(tmp_path):
    store = Store(tmp_path / "db.sqlite3")
    with pytest.raises(sqlite3.DatabaseError):
        with store._connect() as conn:
            conn.executescript("CREATE TABLE example(id); INSERT INTO missing VALUES(1);")
    with store._connect() as conn:
        assert not conn.execute("SELECT name FROM sqlite_master WHERE name='example'").fetchone()


def test_threads_and_processes(tmp_path):
    store = Store(tmp_path / "db.sqlite3")
    def write(n):
        store.add_memory(f"thread record {n}", namespace="alpha")
        store.rebuild_fts()
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(write, range(16)))
    ctx = multiprocessing.get_context("spawn")
    with concurrent.futures.ProcessPoolExecutor(max_workers=3, mp_context=ctx) as pool:
        assert all(pool.map(_process_write, [(str(store.db_path), n) for n in range(9)]))
    with store._connect() as conn:
        assert conn.execute("SELECT count(*) FROM memories").fetchone()[0] == 25
        assert conn.execute("SELECT count(*) FROM memories_fts").fetchone()[0] == 25
    assert store.database_integrity()["ok"]


def test_corruption_content_free(tmp_path):
    path = tmp_path / "db.sqlite3"
    path.write_bytes(b"private sample not a database")
    with pytest.raises(sqlite3.DatabaseError) as error:
        Store(path)
    assert "private sample" not in str(error.value)
    assert str(tmp_path) not in str(error.value)


def test_future_schema_rejected_before_ddl(tmp_path):
    path = tmp_path / "future.sqlite3"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE schema_migrations(version INTEGER PRIMARY KEY,name TEXT,metadata TEXT)")
        conn.execute("INSERT INTO schema_migrations VALUES(99,'future','{}')")
    with pytest.raises(ValueError, match="schema"):
        Store(path)
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall() == [("schema_migrations",)]


def test_connection_churn_does_not_drop_sqlite_file_locks(tmp_path):
    store = Store(tmp_path / "db.sqlite3")
    # Closing an unrelated raw OS fd to the DB/SHM would silently release the
    # active connection's POSIX locks. Exercise concurrent connection creation.
    with store._connect() as first:
        second = store._connect()
        second.close()
        first.execute("INSERT INTO turns(id,namespace,created_at) VALUES('locked','alpha','now')")
    assert store.database_integrity()["ok"]


def test_database_symlink_rejected(tmp_path):
    real = tmp_path / "real"
    real.write_bytes(b"")
    link = tmp_path / "link"
    link.symlink_to(real)
    with pytest.raises((OSError, ValueError)):
        Store(link)
