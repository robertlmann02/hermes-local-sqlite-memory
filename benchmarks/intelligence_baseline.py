"""Offline synthetic capability probes, not an intelligence/parity certification.

No production provider, network, model, or configured memory path is used. The
store is the public assembled implementation. Every run uses a fresh private
TemporaryDirectory under the operator's TMPDIR. A failed probe is a recorded
capability gap, not a healthy regression result. --check exits nonzero on gaps.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import tempfile
from time import perf_counter

from mann_memory import LocalSQLiteMemoryProvider, _Store
from mann_memory.security import trusted_runtime_author

DATASET_VERSION = "synthetic-intelligence-baseline-v1"
FACT = "I prefer carefully documented local software."
CLAIM = "The user prefers carefully documented local software."
AUTHOR = {"id": "synthetic-user", "is_bot": False}


def _message(store, content=FACT, *, author=AUTHOR, session_id=""):
    with trusted_runtime_author(author):
        return store.add_message(content, "alpha", session_id=session_id, role="user")


def _explicit(root):
    store = _Store(root / "memory.sqlite3")
    original = _message(store)
    rows = store.extract_conclusions("alpha")["conclusions"]
    return len(rows) == 1 and rows[0]["content"] == CLAIM and json.loads(rows[0]["metadata"])["premises"][0]["id"] == original["id"]


def _cross_session(root):
    store = _Store(root / "memory.sqlite3")
    first = store.upsert_session("first", "alpha")["id"]
    store.upsert_session("second", "alpha")
    _message(store, session_id=first)
    store.extract_conclusions("alpha")
    return CLAIM in store.reason_context("documented", "alpha")["what_we_know"]


def _assistant_untrusted(root):
    store = _Store(root / "memory.sqlite3")
    with trusted_runtime_author(AUTHOR):
        store.add_message(FACT, "alpha", role="assistant")
    return store.extract_conclusions("alpha")["created_conclusions"] == 0


def _fabricated_evidence(root):
    store = _Store(root / "memory.sqlite3")
    row = store.add_conclusion(CLAIM, "alpha", certainty="explicit", premises=[{"type": "message", "id": "msg_nonexistent"}], review_required=False)
    meta = json.loads(row["metadata"])
    return meta["review_required"] and not meta["evidence_integrity"]["supported"] and not store.reason_context("documented", "alpha")["what_we_know"]


def _foreign_evidence(root):
    store = _Store(root / "memory.sqlite3")
    with trusted_runtime_author(AUTHOR):
        source = store.add_message(FACT, "beta", role="user")
    row = store.add_conclusion(CLAIM, "alpha", certainty="explicit", premises=[{"type": "message", "id": source["id"]}], review_required=False)
    return not json.loads(row["metadata"])["evidence_integrity"]["supported"] and not store.reason_context("documented", "alpha")["what_we_know"]


def _dedup_survivor(root):
    store = _Store(root / "memory.sqlite3")
    for _ in range(2):
        store.add_memory("The synthetic telescope uses local storage.", "alpha")
    result = store.cleanup_memory_hygiene("alpha", dry_run=False)
    return result["archived_memories"] == 1 and len(store.search_memories("telescope", "alpha")) == 1


def _forget_synced_turn(root):
    provider = LocalSQLiteMemoryProvider({"namespace": "alpha", "auto_dream": False})
    provider.initialize("synthetic-session", hermes_home=str(root))
    provider.sync_turn(FACT, "Acknowledged.", turn_author=AUTHOR)
    store = provider._store
    assert store is not None
    conclusions = store.extract_conclusions("alpha")["conclusions"]
    if len(conclusions) != 1:
        raise AssertionError("synthetic fixture did not extract exactly one conclusion")
    store.update_conclusion_status(conclusions[0]["id"], "deleted")
    context = store.reason_context("documented", "alpha")
    return not context["what_we_know"] and not context["messages"] and not context["turns"]


def _same_namespace_subjects(root):
    store = _Store(root / "memory.sqlite3")
    for identity in ("synthetic-user-a", "synthetic-user-b"):
        peer = store.upsert_peer(identity, "alpha", role="user")
        with trusted_runtime_author({"id": identity, "is_bot": False}):
            store.add_message(FACT, "alpha", peer_id=peer["id"], role="user")
    rows = store.extract_conclusions("alpha")["conclusions"]
    return len(rows) == 2 and len({row["peer_id"] for row in rows}) == 2


def _replayed_turn(root):
    provider = LocalSQLiteMemoryProvider({"namespace": "alpha", "auto_dream": False})
    provider.initialize("synthetic-session", hermes_home=str(root))
    transcript = [{"role": "user", "content": FACT, "id": "synthetic-event-1"}]
    for _ in range(2):
        provider.sync_turn(FACT, "Acknowledged.", messages=transcript, turn_author=AUTHOR)
    assert provider._store is not None
    rows = provider._store.search_turns("documented", "alpha")
    return len(rows) == 1


PROBES = (
    ("explicit_preference_evidence", _explicit, "Narrow authenticated template extraction and exact message reference."),
    ("cross_session_namespace_recall", _cross_session, "Namespace continuity only; not session access-control verification."),
    ("assistant_not_user_fact", _assistant_untrusted, "Assistant role cannot establish an authenticated user preference."),
    ("fabricated_evidence_rejected", _fabricated_evidence, "Missing message IDs cannot establish accepted knowledge."),
    ("foreign_namespace_evidence_rejected", _foreign_evidence, "Cross-namespace premises cannot establish accepted knowledge."),
    ("dedup_survivor_recall", _dedup_survivor, "Hygiene must preserve one searchable active exact duplicate."),
    ("forget_synced_turn_copy", _forget_synced_turn, "Retiring a derived claim must suppress its synchronized ordinary-recall copies."),
    ("same_namespace_subject_distinction", _same_namespace_subjects, "Different authenticated people need separate same-text observations."),
    ("replayed_turn_idempotency", _replayed_turn, "Repeated native transcript event must not append another turn."),
)

UNSUPPORTED = (
    "model_assisted_derivation", "dialectic_question_answering", "general_deduction",
    "multi_source_induction", "semantic_contradiction_analysis", "temporal_reasoning",
    "automatic_session_summaries", "learned_user_model", "learned_assistant_model",
    "directional_perspectives", "authorized_session_scope", "semantic_retrieval",
    "recoverable_intelligent_dream_jobs", "cross_platform_identity_linking",
)


def run():
    """Return sanitized observations; no memory content or local paths in output."""
    results = []
    with tempfile.TemporaryDirectory(prefix="mann-intelligence-synthetic-") as directory:
        for name, probe, contract in PROBES:
            root = Path(directory) / name
            root.mkdir(mode=0o700)
            start = perf_counter()
            error_type = ""
            try:
                passed = bool(probe(root))
                status = "passed" if passed else "failed"
            except Exception as exc:
                # Exceptions are not capability failures and must not be counted
                # as expected product defects. Do not log content-bearing text.
                status = "error"
                error_type = type(exc).__name__
            result = {"capability": name, "status": status, "basis": "executed_synthetic_probe", "contract": contract, "seconds": perf_counter() - start}
            if status == "error":
                result["error_type"] = error_type
            results.append(result)
    results.extend({"capability": name, "status": "unsupported", "basis": "static_source_audit", "contract": "No applicable implementation found in the audited baseline."} for name in UNSUPPORTED)
    counts = {status: sum(item["status"] == status for item in results) for status in ("passed", "partial", "failed", "unsupported", "untested", "error")}
    return {
        "dataset_version": DATASET_VERSION,
        "unsupported_inventory_reference": "https://github.com/robertlmann02/hermes-local-sqlite-memory/tree/0ead8e9b0294b6b64b3b59b9c9617ab52355178e",
        "synthetic": True,
        "mann_memory": {"results": results, "counts": counts},
        "honcho": {"status": "untested", "reason": "No isolated reference service or reasoning model was executed. No synthetic or simulated reference answers are substituted."},
        "functional_parity": "not_established",
        "limitations": [
            "Template and safety probes are not an accuracy, semantic recall, or general reasoning evaluation.",
            "Timings are single-run wall latency, not comparative p95/p99 measurements.",
            "Cross-session recall probe does not implement an authorized second-session caller.",
            "Run the same contracts against a pinned isolated Honcho service before making comparison claims.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Exit nonzero for failed or errored Mann probes; unsupported remains explicit.")
    args = parser.parse_args()
    report = run()
    print(json.dumps(report, indent=2, sort_keys=True))
    counts = report["mann_memory"]["counts"]
    return int(bool(counts["error"] or (args.check and counts["failed"])))


if __name__ == "__main__":
    raise SystemExit(main())
