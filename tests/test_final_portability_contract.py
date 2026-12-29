"""Final fail-closed and transactional portability publication contracts."""
import builtins
from pathlib import Path

import pytest

from mann_memory import AccessPolicy, _Store
from mann_memory.portability import TABLES


@pytest.mark.parametrize("dry_run", [True, False])
def test_import_fails_closed_when_security_guard_cannot_import(tmp_path, monkeypatch, dry_run):
    source = _Store(tmp_path / "source.sqlite3")
    memory = source.add_memory("ordinary telescope observation", namespace="alpha")
    transfer = tmp_path / "memory-export.jsonl"
    source.export_jsonl(str(transfer), namespace="alpha")
    target = _Store(tmp_path / "target.sqlite3")
    original_import = builtins.__import__

    def unavailable(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "security" and level == 1 and "memory_guard" in fromlist:
            raise ImportError("synthetic security module unavailable")
        return original_import(name, globals, locals, fromlist, level)

    with monkeypatch.context() as patch:
        patch.setattr(builtins, "__import__", unavailable)
        with pytest.raises(ImportError, match="synthetic security module unavailable"):
            target.import_jsonl(str(transfer), dry_run=dry_run)
    assert target.get_memory(memory["id"]) is None
    assert target.database_integrity()["ok"]


def logical_rows(store):
    with store._connect() as conn:
        return {
            table: [tuple(row) for row in conn.execute(f"SELECT * FROM {table} ORDER BY id")]
            for table in TABLES + ("memories_fts", "turns_fts", "messages_fts", "conclusions_fts")
        }


def test_validated_admin_full_logical_restore_replaces_all_namespaces(tmp_path):
    source = _Store(tmp_path / "source.sqlite3")
    first = source.add_memory("alpha telescope observation", namespace="alpha")
    second = source.add_memory("beta microscope observation", namespace="beta")
    archive = tmp_path / "logical.sqlite3"
    source.backup_sqlite(str(archive))
    target = _Store(tmp_path / "target.sqlite3")
    discarded = target.add_memory("newer gamma record", namespace="gamma")
    with pytest.raises(PermissionError):
        target.restore_sqlite(str(archive), policy=AccessPolicy(trusted_admin=True))
    assert target.get_memory(discarded['id'])
    result = target.restore_sqlite(str(archive), policy=AccessPolicy(trusted_admin=True), full=True)
    assert result["applied_logically"] is True
    assert result["physical_source"] is False
    assert Path(result["pre_restore_backup"]).is_file()
    assert target.get_memory(first["id"])
    assert target.get_memory(second["id"])
    assert target.get_memory(discarded["id"]) is None
    assert target.database_integrity()["ok"]


@pytest.mark.parametrize("scoped", [False, True])
def test_restore_apply_failure_rolls_back_all_logical_and_fts_rows(tmp_path, monkeypatch, scoped):
    source = _Store(tmp_path / "source.sqlite3")
    source.add_memory("archive telescope observation", namespace="alpha")
    archive = tmp_path / "logical.sqlite3"
    source.backup_sqlite(str(archive), namespace="alpha" if scoped else "")
    target = _Store(tmp_path / "target.sqlite3")
    target.add_memory("current alpha observation", namespace="alpha")
    target.add_memory("foreign beta observation", namespace="beta")
    before = logical_rows(target)
    policy = AccessPolicy(namespace="alpha", transfer_root=tmp_path, trusted_admin=not scoped)

    def fail_after_apply(*args):
        raise RuntimeError("synthetic post-apply FTS failure")

    monkeypatch.setattr(target, "_rebuild_transfer_fts", fail_after_apply)
    with pytest.raises(RuntimeError, match="post-apply FTS failure"):
        target.restore_sqlite(str(archive), policy=policy, full=not scoped)
    assert logical_rows(target) == before
    assert target.database_integrity()["ok"]
