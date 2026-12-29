"""Native Hermes retry identity and committed memory entry matching."""
import sqlite3

import pytest

from mann_memory import LocalSQLiteMemoryProvider, _Store


def provider(root, platform="chat", filename="memory.db"):
    p = LocalSQLiteMemoryProvider({"db_path": str(root / filename), "namespace": "alpha"})
    p.initialize("sample", hermes_home=str(root), platform=platform)
    return p


@pytest.mark.parametrize("field", ["platform_message_id", "message_uid"])
def test_native_identity_precedes_transient_ids(tmp_path, field):
    text = "I prefer peppermint tea."
    for platform in ("chat", "other"):
        p = provider(tmp_path, platform)
        for event in ("one", "two"):
            msg = {"role": "user", "content": text, field: event}
            p.sync_turn(text, "OK", messages=[msg])
            retry = dict(msg, id=1, message_id="local", event_id="attempt")
            if field == "platform_message_id":
                retry["message_uid"] = "freshly-staged"
            p.sync_turn(text, "OK", messages=[retry])
    with sqlite3.connect(tmp_path / "memory.db") as db:
        assert db.execute("SELECT count(*) FROM turns").fetchone() == (4,)
        assert db.execute("SELECT count(*) FROM messages").fetchone() == (8,)


def test_committed_entry_preserves_internal_spacing_for_identity(tmp_path):
    p = provider(tmp_path)
    old = "Skylark  label: orange"
    p.on_memory_write("add", "user", "\t" + old + "  \n")
    for wrong in ("orange", "Skylark label: orange"):
        p.on_memory_write("remove", "user", "", {"previous_content": wrong})
        assert "orange" in p.prefetch("Skylark")
    p.on_memory_write("replace", "user", " Skylark label: blue\n", {"previous_content": old})
    assert "orange" not in p.prefetch("Skylark")
    assert "blue" in p.prefetch("Skylark")
    p.on_memory_write("remove", "user", "", {"previous_content": "Skylark label: blue"})
    assert not p.prefetch("Skylark")


def test_restored_mirror_is_inspectable_but_not_authoritative(tmp_path):
    p = provider(tmp_path)
    text = "Skylark label: orange"
    p.on_memory_write("add", "user", text)
    snap = tmp_path / "snapshot"
    _Store(tmp_path / "memory.db").backup_sqlite(snap, namespace="alpha")
    db = _Store(tmp_path / "copy.db")
    db.restore_sqlite(snap, namespace="alpha")
    p = provider(tmp_path, filename="copy.db")
    p._context_limit = 1
    assert not p.prefetch("Skylark")
    (original,) = db.search_memories("Skylark", "alpha")
    p.on_memory_write("add", "user", text)
    assert text in p.prefetch("Skylark")
    p.on_memory_write("remove", "user", "", {"previous_content": text})
    assert not p.prefetch("Skylark")
    assert db.get_memory(original["id"])["status"] == "active"
