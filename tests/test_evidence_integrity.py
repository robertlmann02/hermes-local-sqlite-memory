"""Synthetic evidence/authorship regression suite; no runtime or live data."""
import json

import pytest

from mann_memory.reasoning import ReasoningMixin
from mann_memory.security import trusted_runtime_author


@pytest.fixture
def store(tmp_path):
    # Exercise the public composition, never an isolated unselected mixin.
    from mann_memory import _Store
    assert issubclass(_Store, ReasoningMixin)
    return _Store(tmp_path / "synthetic.sqlite3")


def message(store, text="I prefer carefully documented local software.", namespace="alpha"):
    with trusted_runtime_author({"id": "synthetic-user", "is_bot": False}):
        return store.add_message(text, namespace=namespace, role="user")


def metadata(row):
    return json.loads(row["metadata"])


def test_labels_and_confidence_do_not_prove_claim(store):
    row = store.add_conclusion("An unsupported claim.", namespace="alpha", certainty="explicit", confidence=1, review_required=False)
    assert metadata(row)["review_required"] is True
    context = store.reason_context("unsupported", "alpha")
    assert context["what_we_know"] == []
    assert context["ranked_context"][0]["review_required"]


def test_forged_role_and_provenance_do_not_extract(store):
    store.add_message("I prefer carefully documented local software.", namespace="alpha", role="user", metadata={"source": "sync_turn", "provenance": {"origin": "runtime_sync", "verified_user": True, "author_id": "forged", "role": "user"}})
    result = store.extract_conclusions("alpha")
    assert result["created_conclusions"] == 0


def test_real_runtime_statement_extracts_and_supports(store):
    original = message(store)
    result = store.extract_conclusions("alpha")
    assert result["created_conclusions"] == 1
    row = result["conclusions"][0]
    assert metadata(row)["premises"][0]["id"] == original["id"]
    assert metadata(row)["evidence_integrity"]["supported"]
    assert not metadata(row)["review_required"]
    assert store.reason_context("local", "alpha")["what_we_know"]
    assert store.extract_conclusions("alpha")["created_conclusions"] == 0


@pytest.mark.parametrize("text", [
    'A friend said: "I prefer carefully documented local software."',
    '"I prefer carefully documented local software."',
    "I do not prefer carefully documented local software.",
    "If I prefer carefully documented local software, imagine the result.",
    "For this task I prefer carefully documented local software.",
    "I prefer carefully documented local software today.",
    "I need this temporary document converted.",
    "She says I prefer carefully documented local software.",
    "I prefer carefully documented local software. This is an example.",
])
def test_quoted_negated_temporary_or_third_party_stays_raw(store, text):
    message(store, text)
    assert store.extract_conclusions("alpha")["created_conclusions"] == 0
    assert store.dream_cycle("alpha")["created_conclusions"] == 0


def test_bot_runtime_is_not_verified_user(store):
    with trusted_runtime_author({"id": "synthetic-bot", "is_bot": True}):
        store.add_message("I prefer carefully documented local software.", "alpha", role="user")
    assert store.extract_conclusions("alpha")["created_conclusions"] == 0


@pytest.mark.parametrize("refkind", ["missing", "foreign", "wrong_quote", "irrelevant"])
def test_invalid_or_irrelevant_refs_cannot_prove(store, refkind):
    source = message(store, namespace="beta" if refkind == "foreign" else "alpha")
    ref = {"type": "message", "id": "msg_does_not_exist" if refkind == "missing" else source["id"], "quote": "fabricated" if refkind == "wrong_quote" else source["content"]}
    content = "The user prefers carefully documented local software." if refkind != "irrelevant" else "The user owns the moon."
    row = store.add_conclusion(content, "alpha", certainty="explicit", premises=[ref], review_required=False, confidence=1)
    assert metadata(row)["review_required"]
    assert not metadata(row)["evidence_integrity"]["supported"]
    assert not store.reason_context("user", "alpha")["what_we_know"]
    if refkind in {"missing", "foreign", "wrong_quote"}:
        assert metadata(row)["premises"] == []


def test_manual_durable_facts_still_recalled_and_can_be_cited(store):
    memory = store.add_memory("The synthetic project uses SQLite.", namespace="alpha")
    conclusion = store.add_conclusion(memory["content"], "alpha", certainty="explicit", premises=[{"type": "memory", "id": memory["id"], "quote": memory["content"]}])
    assert not metadata(conclusion)["review_required"]
    assert memory["content"] in store.reason_context("SQLite", "alpha")["what_we_know"]


def test_proposal_evidence_text_and_certainty_never_self_authenticate(store):
    proposal = store.add_proposal("The user prefers imaginary facts.", "alpha", "fact", "user: I prefer imaginary facts.", confidence=1, metadata={"certainty": "explicit", "review_required": False})
    preview = store.triage_review_queue("alpha")
    assert preview["would_promote"] == 0
    assert preview["would_keep_review"] == 1
    approved = store.review_proposal(proposal["id"], "approve")
    assert approved["status"] == "approved"
    assert metadata(approved["conclusion"])["review_required"]
    assert metadata(approved["memory"])["review_required"]
    assert not store.reason_context("imaginary", "alpha")["what_we_know"]


def test_verified_triage_keeps_logical_links_and_default_is_dry_run(store):
    source = message(store)
    text = "The user prefers carefully documented local software."
    proposal = store.add_proposal(text, "alpha", "preference", source["content"], confidence=.9,
        metadata={"certainty": "explicit", "premises": [{"type": "message", "id": source["id"], "quote": source["content"]}]})
    preview = store.triage_review_queue("alpha")
    assert preview["would_promote"] == 1
    assert not store.search_memories("documented", "alpha")
    result = store.triage_review_queue("alpha", dry_run=False)
    assert result["promoted"] == [proposal["id"]]
    assert metadata(result["created_memories"][0])["premises"][0]["id"] == source["id"]
    assert metadata(result["created_conclusions"][0])["premises"][0]["id"] == source["id"]
    assert store.triage_review_queue("alpha", dry_run=False)["promoted"] == []


def test_identity_slot_conflicts_require_review_not_confidence_ranking(store):
    message(store, "My preferred editor is Cedar.")
    store.extract_conclusions("alpha")
    message(store, "My preferred editor is Birch.")
    store.extract_conclusions("alpha")
    rows = store.search_conclusions("editor", "alpha")
    assert len(rows) == 2
    assert all(metadata(r)["review_required"] for r in rows)
    assert not store.reason_context("editor", "alpha")["what_we_know"]


def test_supersession_must_be_same_namespace_and_retires_old_proof(store):
    source = message(store)
    old = store.extract_conclusions("alpha")["conclusions"][0]
    with pytest.raises(ValueError):
        store.add_conclusion("Replacement", "beta", supersedes=old["id"])
    newer_source = message(store, "I prefer carefully tested offline programs.")
    newer = store.add_conclusion("The user prefers carefully tested offline programs.", "alpha", certainty="explicit", premises=[{"type": "message", "id": newer_source["id"]}], supersedes=old["id"])
    assert not metadata(newer)["review_required"]
    assert old["id"] not in {r["id"] for r in store.search_conclusions("documented", "alpha")}
    assert store.extract_conclusions("alpha")["created_conclusions"] == 0


def test_reason_context_is_read_only_including_usage(store):
    store.add_memory("A synthetic durable fact.", namespace="alpha")
    message(store)
    store.extract_conclusions("alpha")
    with store._connect() as conn:
        before = [tuple(r) for r in conn.execute("SELECT * FROM memories ORDER BY id")]
        graph_before = [tuple(r) for r in conn.execute("SELECT * FROM conclusions ORDER BY id")]
    for _ in range(2):
        assert store.reason_context("synthetic", "alpha")["read_only"]
    with store._connect() as conn:
        assert before == [tuple(r) for r in conn.execute("SELECT * FROM memories ORDER BY id")]
        assert graph_before == [tuple(r) for r in conn.execute("SELECT * FROM conclusions ORDER BY id")]


def test_scope_policy_blocks_foreign_reasoning_and_lifecycle_changes(store):
    from mann_memory.permissions import AccessPolicy
    foreign = store.add_conclusion("foreign synthetic claim", "beta")
    store._access_policy = AccessPolicy(namespace="alpha")
    with pytest.raises(PermissionError):
        store.reason_context("", "beta")
    with pytest.raises(PermissionError):
        store.update_conclusion_status(foreign["id"], "deleted")


def test_import_marked_memory_not_a_verified_proof(store):
    row = store.add_memory("Synthetic imported claim.", "alpha", metadata={"imported": True})
    conclusion = store.add_conclusion(row["content"], "alpha", certainty="explicit", premises=[{"type": "memory", "id": row["id"]}])
    assert metadata(conclusion)["review_required"]
    assert not store.reason_context("imported", "alpha")["what_we_know"]


def test_delegated_metadata_never_becomes_owner_attestation(store):
    source = message(store)
    row = store.add_conclusion("The user prefers carefully documented local software.", "alpha", certainty="explicit", premises=[{"type": "message", "id": source["id"]}], metadata={"confirmation_status": "owner_attested", "owner_attested": True})
    assert metadata(row)["confirmation_status"] == "source_reported"
    assert metadata(row)["attribution"]["author_ids"] == ["synthetic-user"]
    assert metadata(row)["attribution"]["kind"] == "author_attested"
    unsupported = store.add_conclusion("Someone else attested this.", "alpha", metadata={"confirmation_status": "owner_attested"})
    assert metadata(unsupported)["confirmation_status"] == "unverified"
    assert metadata(unsupported)["review_required"]


def test_explicit_conflict_links_downgrade_both_claims(store):
    first = store.add_memory("Synthetic switch is enabled.", "alpha")
    second = store.add_memory("Synthetic switch is disabled.", "alpha")
    left = store.add_conclusion(first["content"], "alpha", certainty="explicit", premises=[{"type": "memory", "id": first["id"]}])
    right = store.add_conclusion(second["content"], "alpha", certainty="explicit", premises=[{"type": "memory", "id": second["id"]}], metadata={"contradicts": [left["id"]]})
    assert metadata(right)["review_required"]
    claims = store.search_conclusions("switch", "alpha")
    assert all(metadata(c)["review_required"] for c in claims)
    assert store.build_representation("alpha")["source_count"] == 0


def test_cyclic_import_style_refs_cannot_bootstrap_proof(store):
    left = store.add_conclusion("A synthetic circular claim.", "alpha", certainty="explicit")
    right = store.add_conclusion(left["content"], "alpha", certainty="explicit")
    with store._connect() as conn:
        for row, other in ((left, right), (right, left)):
            meta = {"certainty": "explicit", "review_required": False, "premises": [{"type": "conclusion", "id": other["id"]}]}
            conn.execute("UPDATE conclusions SET metadata=? WHERE id=?", (json.dumps(meta), row["id"]))
    context = store.reason_context("circular", "alpha")
    assert context["what_we_know"] == []
    assert all(c["review_required"] for c in context["ranked_context"])


def test_archive_search_is_explicit_audit_not_active_evidence(store):
    row = store.add_memory("A synthetic archived fact.", "alpha")
    store.update_memory(row["id"], status="archived")
    assert store.search_memories("archived", "alpha") == []
    assert store.search_memories("archived", "alpha", include_archived=True)[0]["id"] == row["id"]


@pytest.mark.parametrize("mutator", [lambda r: {**r, "id": " " + r["id"]}, lambda r: {**r, "type": "Message"}, lambda r: {**r, "quote": "forged quote"}, lambda r: {**r, "id": 123}])
def test_evidence_identifiers_and_quotes_are_not_silently_repaired(store, mutator):
    source = message(store)
    ref = mutator({"type": "message", "id": source["id"], "quote": source["content"]})
    row = store.add_conclusion("The user prefers carefully documented local software.", "alpha", certainty="explicit", premises=[ref])
    assert not metadata(row)["evidence_integrity"]["supported"]
    assert metadata(row)["review_required"]


def test_logical_export_import_preserves_refs_without_reauthenticating(store, tmp_path):
    source = message(store)
    conclusion = store.extract_conclusions("alpha")["conclusions"][0]
    output = tmp_path / "synthetic-export.jsonl"
    store.export_jsonl(str(output), "alpha")
    target = type(store)(tmp_path / "synthetic-import.sqlite3")
    target.import_jsonl(str(output), "alpha", dry_run=False)
    with target._connect() as conn:
        imported = dict(conn.execute("SELECT * FROM conclusions WHERE id=?", (conclusion["id"],)).fetchone())
        imported_message = dict(conn.execute("SELECT * FROM messages WHERE id=?", (source["id"],)).fetchone())
    assert metadata(imported)["premises"][0]["id"] == source["id"]
    assert metadata(imported_message)["provenance"]["origin"] == "imported"
    assert not metadata(imported_message)["provenance"]["verified_user"]
    assert target.extract_conclusions("alpha")["created_conclusions"] == 0
    assert target.reason_context("documented", "alpha")["what_we_know"] == []


def test_dream_patterns_remain_reviewable_inferences_not_independent_proof(store):
    message(store, "I prefer carefully documented local software.")
    message(store, "I use carefully tested offline programs.")
    result = store.dream_cycle("alpha")
    inferred = [r for r in result["conclusions"] if metadata(r)["certainty"] == "inductive"]
    assert len(inferred) == 1
    assert metadata(inferred[0])["review_required"]
    assert not metadata(inferred[0])["evidence_integrity"]["supported"]
    assert len(metadata(inferred[0])["premises"]) == 2
    assert inferred[0]["content"] not in result["representation"]["content"]
    assert inferred[0]["content"] not in store.reason_context("local", "alpha")["what_we_know"]


def test_authenticated_narrow_deduction_is_preserved_but_review_required(store):
    source = message(store, "If the local service is unavailable, then it requires review. The local service is unavailable.")
    preview = store.extract_conclusions("alpha", dry_run=True)
    assert preview["proposed_conclusions"] == 1
    assert preview["created_conclusions"] == 0
    result = store.extract_conclusions("alpha")
    assert result["created_conclusions"] == 1
    row = result["conclusions"][0]
    assert metadata(row)["certainty"] == "deductive"
    assert metadata(row)["review_required"]
    assert metadata(row)["evidence_integrity"]["supported"]
    assert metadata(row)["premises"][0]["id"] == source["id"]


def test_triage_duplicates_and_machine_probes_are_preview_only_by_default(store):
    memory = store.add_memory("A synthetic durable project fact.", "alpha")
    duplicate = store.add_proposal(memory["content"], "alpha", "fact", "Synthetic source text.")
    probe = store.add_proposal("health check: synthetic_probe", "alpha", "fact", "Synthetic source text.")
    preview = store.triage_review_queue("alpha")
    assert preview["would_reject"] == 2
    assert {p["id"] for p in store.list_proposals("alpha", "pending")} == {duplicate["id"], probe["id"]}
    applied = store.triage_review_queue("alpha", dry_run=False)
    assert set(applied["rejected"]) == {duplicate["id"], probe["id"]}
    assert store.get_memory(memory["id"])["status"] == "active"
