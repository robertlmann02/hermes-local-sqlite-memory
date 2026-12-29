"""SQLite lifecycle hardening without changing the native storage API."""
from __future__ import annotations

from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3
import stat
import threading
from typing import Any

_OPEN_LOCK = threading.RLock()


class ClosingConnection(sqlite3.Connection):
    """A transaction context *also* owns and closes its connection."""

    def __enter__(self):
        try:
            super().__enter__()
            if not self.in_transaction:
                self.execute("BEGIN IMMEDIATE")
            return self
        except BaseException:
            # A failed __enter__ never receives __exit__, including on timeout.
            self.close()
            raise

    def __exit__(self, *exc):
        try:
            # Keep derived retirement keys atomic with their source writes.
            # Legacy stores and logical snapshots do not install this index.
            if (exc[0] is None and self.in_transaction and self.total_changes
                    and self.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='retirement_pending'").fetchone()):
                from .retirement import _refresh
                _refresh(self)
            return super().__exit__(*exc)
        finally:
            self.close()

    def execute(self, sql, parameters=()):
        try:
            return super().execute(sql, parameters)
        except sqlite3.DatabaseError as exc:
            # SQL/values/file names must not escape through error text.
            raise type(exc)("database operation failed") from None

    def executescript(self, script):
        # sqlite3.executescript implicitly commits pending work. Execute complete
        # statements individually instead so schema initialization is atomic too.
        statement = ""
        for character in script:
            statement += character
            if character == ";" and sqlite3.complete_statement(statement):
                self.execute(statement)
                statement = ""
        if statement.strip():
            self.execute(statement)
        return self.cursor()


class DatabaseMixin:
    db_path: Path
    _lock: Any
    _rebuild_fts_locked: Any

    def __init__(self, db_path):
        # Restrict newly created directories without chmod'ing operator-owned
        # ancestors. Path.mkdir(parents=True) would ignore mode for ancestors.
        parent = Path(db_path).expanduser().parent
        missing = []
        current = parent
        while not current.exists():
            missing.append(current)
            current = current.parent
        for directory in reversed(missing):
            try:
                directory.mkdir(mode=0o700)
            except FileExistsError:
                if not directory.is_dir():
                    raise ValueError("unsafe database directory") from None
        self._transaction = threading.local()
        super().__init__(db_path)

    @contextmanager
    def atomic(self):
        """Join ordinary store operations in one thread-local BEGIN IMMEDIATE."""
        with self._lock, self._connect() as conn:
            if getattr(self._transaction, 'conn', None) is not None:
                yield
                return
            self._transaction.conn = conn
            try:
                yield
            finally:
                del self._transaction.conn

    @staticmethod
    @contextmanager
    def _borrow(conn):
        # A nested context may fail and be caught by its caller. Preserve
        # rollback semantics without committing or closing the outer writer.
        conn.execute('SAVEPOINT store_operation')
        try:
            yield conn
        except BaseException:
            if conn.in_transaction:
                conn.execute('ROLLBACK TO store_operation')
                conn.execute('RELEASE store_operation')
            raise
        else:
            conn.execute('RELEASE store_operation')

    def _connect(self):
        current_transaction = getattr(self._transaction, 'conn', None)
        if current_transaction is not None:
            return self._borrow(current_transaction)
        path = Path(self.db_path)
        # Never open/close auxiliary file descriptors on an existing SQLite DB
        # or SHM: POSIX close releases *all* process fcntl locks on that inode,
        # including locks held by another SQLite connection in this process.
        with _OPEN_LOCK:
            try:
                info = path.stat(follow_symlinks=False)
            except FileNotFoundError:
                try:
                    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
                except FileExistsError:
                    pass  # Another process created the same fresh database.
                else:
                    os.close(fd)
                info = path.stat(follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid():
                raise ValueError("unsafe database file")
            os.chmod(path, 0o600, follow_symlinks=False)
            for suffix in ("-wal", "-shm", "-journal"):
                side = Path(str(path) + suffix)
                try:
                    st = side.stat(follow_symlinks=False)
                except FileNotFoundError:
                    continue
                if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_uid != os.getuid():
                    raise ValueError("unsafe database auxiliary file")
                try:
                    os.chmod(side, 0o600, follow_symlinks=False)
                except FileNotFoundError:
                    pass  # Last connection can checkpoint/remove a sidecar.
            conn = sqlite3.connect(str(path), timeout=30, factory=ClosingConnection)
            current = path.stat(follow_symlinks=False)
            if (info.st_dev, info.st_ino) != (current.st_dev, current.st_ino):
                conn.close()
                raise ValueError("database path changed")
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA busy_timeout=30000")
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=FULL")
            return conn
        except Exception:
            conn.close()
            raise

    def _init_db(self):
        # Validate version before the legacy initializer can apply any DDL.
        with self._lock, self._connect() as conn:
            if conn.execute("SELECT 1 FROM sqlite_master WHERE name='schema_migrations' AND type='table'").fetchone():
                versions = [r[0] for r in conn.execute("SELECT version FROM schema_migrations")]
                if not versions or any(v != 1 for v in versions):
                    raise ValueError("unsupported database schema")
        super()._init_db()  # type: ignore[misc] -- native storage MRO hook
        # Additive indexes only; schema stays version 1. No rewrite of rows,
        # columns, table constraints or migration history.
        with self._lock, self._connect() as conn:
            versions = [r[0] for r in conn.execute("SELECT version FROM schema_migrations")]
            if not versions or any(v != 1 for v in versions):
                raise ValueError("unsupported database schema")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_turns_ns_created ON turns(namespace, created_at)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_memories_ns_updated ON memories(namespace, updated_at)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_ns_peer ON messages(namespace, peer_id)")

    def rebuild_fts(self):
        # BEGIN IMMEDIATE serializes other processes, not just this Store's RLock.
        with self._lock, self._connect() as conn:
            conn.execute("ROLLBACK")
            conn.execute("BEGIN IMMEDIATE")
            self._rebuild_fts_locked(conn)

    def database_integrity(self):
        with self._lock, self._connect() as conn:
            ok = conn.execute("PRAGMA quick_check").fetchone()[0] == "ok"
            foreign_keys = not conn.execute("PRAGMA foreign_key_check").fetchall()
        return {"ok": ok and foreign_keys, "schema_version": 1}
