"""Regression checks for failed transaction admission and new data directories."""
import sqlite3

import pytest

from mann_memory import _Store
from mann_memory.database import ClosingConnection


def test_failed_transaction_entry_closes_connection():
    class RejectedTransaction(ClosingConnection):
        def execute(self, sql, parameters=()):
            if sql == "BEGIN IMMEDIATE":
                raise sqlite3.OperationalError("synthetic admission failure")
            return super().execute(sql, parameters)

    conn = sqlite3.connect(":memory:", factory=RejectedTransaction)
    with pytest.raises(sqlite3.OperationalError, match="synthetic admission"):
        with conn:
            pytest.fail("transaction admission should fail")
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1")


def test_new_database_directories_are_private_without_changing_existing_parent(tmp_path):
    original_mode = tmp_path.stat().st_mode
    store = _Store(tmp_path / "new-parent" / "memory-data" / "memory.sqlite3")
    assert store.database_integrity()["ok"]
    assert (tmp_path / "new-parent").stat().st_mode & 0o777 == 0o700
    assert store.db_path.parent.stat().st_mode & 0o777 == 0o700
    assert tmp_path.stat().st_mode == original_mode
