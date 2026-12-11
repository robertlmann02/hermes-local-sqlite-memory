"""Synthetic dispatch regressions: IDs and labels are never capabilities."""
import json
from dataclasses import FrozenInstanceError
import pytest
from mann_memory import LocalSQLiteMemoryProvider, _Store
from mann_memory.permissions import AccessPolicy


def make_provider(tmp_path, namespace="alpha", **config):
    provider = LocalSQLiteMemoryProvider({"namespace": namespace, "db_path": str(tmp_path / "shared.sqlite3"), "auto_dream": False, **config})
    provider.initialize("common-session", hermes_home=str(tmp_path))
    return provider


def call(provider, tool, **args):
    return json.loads(provider.handle_tool_call("mann_memory_" + tool, args, admin=True, role="administrator", namespace="beta"))


@pytest.mark.parametrize("value", ["", None, " a", "a b", "a/b", "a" * 65, "a\u00e9", 1])
def test_invalid_explicit_namespace_fails(tmp_path, value):
    provider = make_provider(tmp_path)
    assert not call(provider, "store", content="Safe preference.", namespace=value)["success"]


def test_policy_is_immutable_and_copies_grants():
    aliases = {"legacy label": "canonical"}
    policy = AccessPolicy("canonical", frozenset(), False, aliases)
    aliases["legacy label"] = "foreign"
    assert policy.resolve("legacy label") == "canonical"
    with pytest.raises((FrozenInstanceError, AttributeError)):
        policy.trusted_admin = True
    with pytest.raises(TypeError):
        policy.legacy_aliases["new"] = "foreign"
    assert policy.default_namespace == "canonical"
    assert policy.namespaces == frozenset({"canonical"})
    with pytest.raises(PermissionError):
        policy.require_admin()


def test_explicit_alias_does_not_lossily_merge(tmp_path):
    provider = make_provider(tmp_path, namespace="Team-A", namespace_aliases={"old label": "Team-A"})
    assert call(provider, "store", content="First stable fact.", namespace="old label")["success"]
    assert not call(provider, "store", content="Second stable fact.", namespace="team_a")["success"]
    assert provider._access_policy.default_namespace == "Team-A"


@pytest.mark.parametrize("tool, action", [("manage", "show"), ("manage", "update"), ("manage", "archive"), ("manage", "delete"), ("forget", "archive")])
def test_foreign_memory_id_denied(tmp_path, tool, action):
    provider = make_provider(tmp_path)
    raw = _Store(tmp_path / "shared.sqlite3")
    foreign = raw.add_memory("Foreign stable fact.", "beta")
    result = call(provider, tool, action=action, memory_id=foreign["id"], content="Changed", namespace="alpha")
    assert not result["success"]
    assert raw.get_memory(foreign["id"])["content"] == "Foreign stable fact."
    assert raw.get_memory(foreign["id"])["status"] == "active"


def test_foreign_review_and_graph_references_denied(tmp_path):
    provider = make_provider(tmp_path)
    raw = _Store(tmp_path / "shared.sqlite3")
    proposal = raw.add_proposal("Foreign preference.", "beta", "fact", "manual")
    peer = raw.upsert_peer("person", "beta")
    session = raw.upsert_session("foreign-session", "beta")
    message = raw.add_message("Foreign source.", "beta")
    conclusion = raw.add_conclusion("Foreign conclusion.", "beta")
    representation = raw.build_representation("beta")
    turn = raw.add_turn("Foreign source turn.", "Reply.", "beta", "foreign-turn-session")
    foreign_memory = raw.add_memory("Foreign durable evidence.", "beta")
    for kind, row in [("memory", foreign_memory), ("proposal", proposal), ("peer", peer), ("session", session), ("message", message), ("conclusion", conclusion), ("representation", representation), ("turn", turn)]:
        assert not call(provider, "graph", action="add_conclusion", content="Claim.", premises=[{"type": kind, "id": row["id"]}])["success"]
    assert not call(provider, "review", action="approve", proposal_id=proposal["id"])["success"]
    for args in ({"peer_id": peer["id"]}, {"session_id": session["id"]}, {"premises": [{"type": "message", "id": message["id"]}]}, {"supersedes": conclusion["id"]}):
        assert not call(provider, "graph", action="add_conclusion", content="Claim.", **args)["success"]
    assert not call(provider, "graph", action="build_representation", peer_id=peer["id"])["success"]


def test_ordinary_crud_graph_review_and_scoped_status(tmp_path):
    provider = make_provider(tmp_path)
    raw = _Store(tmp_path / "shared.sqlite3")
    raw.add_memory("Foreign stable fact.", "beta")
    own = call(provider, "store", content="Own stable fact.")["memory"]
    assert call(provider, "manage", action="show", memory_id=own["id"])["success"]
    assert call(provider, "manage", action="update", memory_id=own["id"], content="Updated stable fact.")["success"]
    proposal = call(provider, "review", action="propose", content="Another stable fact.")["proposal"]
    assert call(provider, "review", action="approve", proposal_id=proposal["id"])["success"]
    assert call(provider, "graph", action="add_message", content="A message.", role="user")["success"]
    status = call(provider, "status")["status"]
    assert "beta" not in json.dumps(status)
    assert "db_path" not in status


def test_operator_allowlist_and_explicit_admin_only(tmp_path):
    provider = make_provider(tmp_path, allowed_namespaces=["beta"])
    assert call(provider, "store", content="Allowed fact.", namespace="beta")["success"]
    assert not call(provider, "store", content="Denied fact.", namespace="gamma", access_mode="administrator")["success"]
    admin = make_provider(tmp_path, access_mode="administrator")
    assert call(admin, "store", content="Operator fact.", namespace="gamma")["success"]


def test_read_only_grants_allow_facts_not_mutation(tmp_path):
    provider = make_provider(tmp_path, read_only_namespaces=["shared"])
    raw = _Store(tmp_path / "shared.sqlite3")
    row = raw.add_memory("Shared stable fact.", "shared")
    assert call(provider, "search", query="Shared", namespace="shared")["success"]
    assert call(provider, "manage", action="show", memory_id=row["id"])["success"]
    for tool, args in [("store", {"content": "Forbidden fact.", "namespace": "shared"}), ("manage", {"action": "update", "memory_id": row["id"], "content": "Changed"}), ("forget", {"memory_id": row["id"]})]:
        assert not call(provider, tool, **args)["success"]
    assert raw.get_memory(row["id"])["content"] == "Shared stable fact."
    assert raw.get_memory(row["id"])["last_used_at"] is None


def test_provider_cannot_be_rebound(tmp_path):
    provider = make_provider(tmp_path)
    with pytest.raises(RuntimeError):
        provider.initialize("another-session", hermes_home=str(tmp_path), access_mode="administrator")
    assert provider._access_policy.default_namespace == "alpha"
    assert not provider._access_policy.admin


def test_shared_external_session_id_never_overwrites_foreign(tmp_path):
    alpha = make_provider(tmp_path, "alpha")
    beta = make_provider(tmp_path, "beta")
    alpha.sync_turn("I prefer plain tea every morning.", "Noted.", turn_author={"id": "person-a"})
    beta.sync_turn("I prefer strong coffee every morning.", "Noted.", turn_author={"id": "person-b"})
    raw = _Store(tmp_path / "shared.sqlite3")
    with raw._connect() as conn:
        sessions = [dict(r) for r in conn.execute("SELECT * FROM memory_sessions")]
        messages = [dict(r) for r in conn.execute("SELECT * FROM messages")]
    assert len(sessions) == 2
    assert len({r["id"] for r in sessions}) == 2
    assert len(messages) == 4
    owners = {r["id"]: r["namespace"] for r in sessions}
    assert all(owners[m["session_id"]] == m["namespace"] for m in messages)
