"""Meaningful, bounded transfer previews without ordinary quarantine disclosure."""
import json

from mann_memory import LocalSQLiteMemoryProvider, _Store


def test_import_preview_describes_candidates_and_conflicts_without_writing(tmp_path):
    source = _Store(tmp_path / "source.sqlite3")
    memory = source.add_memory("A synthetic project uses blue diagrams.", namespace="alpha")
    first = tmp_path / "first.jsonl"
    source.export_jsonl(first, namespace="alpha")
    target = _Store(tmp_path / "target.sqlite3")
    preview = target.import_jsonl(first, namespace="alpha", dry_run=True)
    row = next(item for item in preview["previews"] if item["id"] == memory["id"])
    assert row["action"] == "insert"
    assert "blue diagrams" in row["content"]
    assert preview["stats"]["inserted"] == 0
    assert target.search_memories("diagrams", "alpha") == []
    target.import_jsonl(first, namespace="alpha", dry_run=False)
    source.update_memory(memory["id"], content="A synthetic project uses green diagrams.")
    changed = tmp_path / "changed.jsonl"
    source.export_jsonl(changed, namespace="alpha")
    conflict = target.import_jsonl(changed, namespace="alpha", dry_run=True, overwrite=True)
    row = next(item for item in conflict["previews"] if item["id"] == memory["id"])
    assert row["action"] == "overwrite"
    assert conflict["stats"]["conflicts"] >= 1
    assert "blue diagrams" in target.get_memory(memory["id"])["content"]


def test_ordinary_quarantine_import_preview_is_redacted(tmp_path):
    source = _Store(tmp_path / "source.sqlite3")
    token = "sk-" + "SYNTHETIC1234567890abcdefABCDEF1234567890"
    proposal = source.add_proposal("Remember this: " + token, namespace="alpha", proposed_type="fact", evidence="Synthetic fixture evidence.")
    assert proposal["status"] == "quarantined"
    transfer = tmp_path / "quarantine.jsonl"
    source.export_jsonl(transfer, namespace="alpha")
    provider = LocalSQLiteMemoryProvider({"namespace": "alpha", "db_path": str(tmp_path / "target.sqlite3"), "portability_root": str(tmp_path)})
    provider.initialize("synthetic", hermes_home=str(tmp_path))
    result = json.loads(provider.handle_tool_call("mann_memory_portability", {"action": "import_jsonl", "path": str(transfer), "dry_run": True}))
    assert result["success"]
    assert token not in json.dumps(result)
    item = next(item for item in result["import_result"]["previews"] if item["id"] == proposal["id"])
    assert item["redacted"] is True
    assert "content" not in item
