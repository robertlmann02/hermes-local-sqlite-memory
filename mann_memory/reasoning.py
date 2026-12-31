"""Bounded local reasoning with live, namespace-scoped evidence checks.

Certainty and role labels are descriptions, never authentication. Historical
unverified rows remain inspectable but do not become proof. No model or network
is used. A forgotten claim suppresses reuse of its source rows conservatively.
"""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
import re
import threading
import uuid

_TABLES = {"memory": "memories", "message": "messages", "turn": "turns",
           "conclusion": "conclusions", "proposal": "review_queue",
           "representation": "representations", "peer": "peers", "session": "memory_sessions"}
_LOCAL = threading.local()
_MAX = 200


def _legacy():
    from . import _legacy as legacy
    return legacy


def _meta(row):
    raw = row.get("metadata", {})
    if isinstance(raw, dict):
        return dict(raw)
    try:
        value = json.loads(raw or "{}")
        return value if isinstance(value, dict) else {}
    except (TypeError, ValueError):
        return {}


def _key(text):
    return " ".join(str(text or "").casefold().split()).strip(" .!?")


def _bound(limit, default=24):
    return max(1, min(int(limit or default), _MAX))


def _personal(content):
    return bool(re.search(r"\b(?:my|mine|i|me|the user|you|your)\b", content, re.I))


def _verified(row):
    p = _meta(row).get("provenance", {})
    return (isinstance(p, dict) and p.get("origin") == "runtime_sync"
            and p.get("verified_user") is True and p.get("role") == "user"
            and isinstance(p.get("author_id"), str) and bool(p["author_id"].strip())
            and row.get("role", "user") == "user")


def _extract(row):
    """Only complete, unquoted durable statements; ambiguity stays raw evidence."""
    if not _verified(row):
        return []
    text = str(row.get("content", "")).strip()
    if len(text) > 2000 or not text:
        return []
    # Intentionally over-conservative: no substring mining from reported speech,
    # questions, negations, conditionals (except the complete deductive form),
    # temporary requests, pasted code, examples, or third-party attributions.
    if re.search(r'["“”‘’`<>\n?]|(?:^|\s)>|\b(?:not|never|no longer|don[’\x27]t|doesn[’\x27]t|hypothetical|imagine|example|quoted|said|says|pretend|today|tomorrow|tonight|temporar\w*|this (?:task|session|time|week)|for now|for this|just this|someone|they|he|she)\b', text, re.I):
        return []
    if re.search(r"\b(?:only|while|until|during|currently|at the moment|for (?:the|a|an) (?:current |next |present )?(?:task|session|request))\b", text, re.I):
        return []
    legacy = _legacy()
    # Full-message anchoring prevents a matching first-person substring from
    # turning another person's statement into the runtime user's preference.
    direct = re.fullmatch(r'(?:I (prefer|use) (.{8,220}?)|My ([A-Za-z][A-Za-z0-9_ -]{2,60}?) is (.{3,180}?)|(?:Please remember|Remember this)[:\s]+(.{8,240}?))[.!]?', text, re.I)
    deduction = re.fullmatch(r'If (.{3,160}?), then (.{3,180}?)\.\s*\1\.', text, re.I)
    if not direct and not deduction:
        return []
    # Keep the legacy eligibility checks and evidence shape, but never use
    # a substring match as the value or as a second independent statement.
    proposals = [p for p in legacy._extract_reasoned_conclusions_from_message(row)
                 if p.get("certainty") == ("deductive" if deduction else "explicit")][:1]
    if direct and proposals:
        verb, body, slot, value, reminder = direct.groups()
        if re.search(r'!|\.(?=\s|$)', body or value or reminder):
            return []
        if slot:
            statement = legacy._ensure_sentence(f"The user's {slot.strip()} is {value.strip()}")
        elif verb:
            statement = legacy._user_statement_to_third_person(verb.lower() + 's', body)
        else:
            statement = legacy._ensure_sentence(reminder)
        proposals[0]['content'] = statement
    for proposal in proposals:
        proposal["premises"][0]["quote"] = text[:240]
    return proposals


class ReasoningMixin:
    def _reason_namespace(self, namespace):
        from .permissions import strict_namespace
        policy = getattr(self, "_access_policy", None)
        return policy.authorize_namespace(namespace) if policy is not None else strict_namespace(namespace)

    @contextmanager
    def _reasoning_lease(self, namespace):
        """Nonblocking, process-safe namespace maintenance lock; nested-safe.

        Keep the lock inode after closing: unlinking creates an interprocess
        race. No PID files, polling loops, or stale-lease cleanup are needed.
        """
        namespace = self._reason_namespace(namespace)
        path = os.path.realpath(os.fspath(self.db_path))
        digest = hashlib.sha256((path + "\0" + namespace).encode()).hexdigest()[:24]
        lockpath = os.path.join(os.path.dirname(path), ".mann-reasoning-" + digest + ".lock")
        held = getattr(_LOCAL, "held", None)
        if held is None or getattr(_LOCAL, "pid", None) != os.getpid():
            held = _LOCAL.held = set()
            _LOCAL.pid = os.getpid()
        if lockpath in held:
            yield
            return
        fd = os.open(lockpath, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
        try:
            os.fchmod(fd, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise RuntimeError("namespace maintenance already running") from exc
            held.add(lockpath)
            try:
                yield
            finally:
                held.discard(lockpath)
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    def _reason_rows(self, table, namespace, limit=200, *, session_id="", peer_id=""):
        namespace = self._reason_namespace(namespace)
        if table not in _TABLES.values():
            raise ValueError("unsupported evidence table")
        where = "namespace=?"
        args = [namespace]
        if session_id:
            where += " AND session_id=?"
            args.append(session_id)
        if peer_id:
            where += " AND peer_id=?"
            args.append(peer_id)
        with self._lock, self._connect() as conn:
            return [dict(r) for r in conn.execute(
                f"SELECT * FROM {table} WHERE {where} ORDER BY created_at DESC, id DESC LIMIT ?",
                (*args, _bound(limit))).fetchall()]

    def _reason_row(self, kind, rid, namespace):
        namespace = self._reason_namespace(namespace)
        table = _TABLES.get(kind)
        if not table or not isinstance(rid, str) or not rid or len(rid) > 160:
            return None
        with self._lock, self._connect() as conn:
            row = conn.execute(f"SELECT * FROM {table} WHERE id=? AND namespace=?", (rid, namespace)).fetchone()
        return dict(row) if row else None

    def _init_db(self):
        from .retirement import install
        super()._init_db()
        with self._lock, self._connect() as conn:
            install(conn)

    def _retired_evidence(self, namespace):
        from .retirement import Retirement
        index = Retirement(self, self._reason_namespace(namespace))
        return index, index, index.incomplete

    def _disputed_sources(self, namespace):
        # A conflict may not match the query or be in the ranking window.
        # Include historical rows written before conflict-aware recall.
        refs, texts = set(), {}
        with self.atomic(), self._connect() as conn:
            for row in conn.execute("""SELECT namespace, content, metadata FROM conclusions
                    WHERE namespace=? AND status='active'
                    AND (metadata LIKE '%conflicts_with%' OR metadata LIKE '%contradicts%')""", (namespace,)):
                meta = _meta(dict(row))
                if not (meta.get("conflicts_with") or meta.get("contradicts")):
                    continue
                texts.setdefault(_key(row["content"]), set()).add(self._claim_author(dict(row)))
                refs.update(p["id"] for p in _legacy()._normalize_premises(meta.get("premises")) if p["type"] == "memory")
        return refs, texts

    def _statement_disputed(self, statements, namespace, content, premises):
        speakers = statements.get(_key(content))
        if not speakers:
            return False
        # Only independent authenticated evidence can disambiguate identical
        # wording. Unknown or mixed attribution stays conservatively blocked.
        speaker = self._claim_author({"namespace": namespace, "metadata": {"premises": premises}})
        return not speaker or None in speakers or speaker in speakers

    def _eligible(self, row, kind):
        meta = _meta(row)
        guard = meta.get("guard", {})
        if row.get("status", "active") not in ({"pending", "approved"} if kind == "proposal" else {"active"}):
            return False
        if meta.get("quarantined") or meta.get("deleted") or meta.get("retired"):
            return False
        if isinstance(guard, dict) and (guard.get("quarantine") or guard.get("quarantined")):
            return False
        # Re-evaluate historical/imported payloads, not just their stored guard.
        from .security import memory_guard
        content = row.get("content", row.get("user_content", ""))
        return not memory_guard(content, namespace=row["namespace"], memory_type="fact").get("quarantine")

    def _validate_evidence(self, premises, namespace, *, content="", certainty="unspecified", seen=None, budget=None, retirement=None, disputes=None):
        valid, errors, supports = [], [], []
        if isinstance(premises, str):
            try:
                premises = json.loads(premises)
            except ValueError:
                premises = None
        normalized = []
        if isinstance(premises, list):
            if len(premises) > 20:
                errors.append("evidence_reference_limit")
            for ref in premises[:20]:
                if (not isinstance(ref, dict) or not isinstance(ref.get("type"), str) or ref.get("type") not in _TABLES
                        or not isinstance(ref.get("id"), str) or not ref["id"]
                        or len(ref["id"]) > 160 or ref["id"] != ref["id"].strip()
                        or ("quote" in ref and (not isinstance(ref["quote"], str) or len(ref["quote"]) > 240))):
                    errors.append("invalid_reference_shape")
                    continue
                normalized.append({k: ref[k] for k in ("type", "id", "quote") if k in ref})
        seen = set(seen or ())
        budget = [128] if budget is None else budget
        retirement = self._retired_evidence(namespace) if retirement is None else retirement
        retired, retired_text, overflow = retirement
        if overflow:
            return [], ["retirement_window_exceeded"], False
        if not normalized:
            return [], errors + ["missing_evidence"], False
        disputes = self._disputed_sources(namespace) if disputes is None else disputes
        disputed, statements = disputes
        # A malformed ref must not disappear silently while the remaining refs
        # upgrade a claim. Ignore only the legacy string/list representation.
        if isinstance(premises, list) and len(premises) != len(normalized):
            errors.append("invalid_reference_shape")
        for ref in normalized:
            budget[0] -= 1
            if budget[0] < 0:
                errors.append("evidence_budget_exceeded")
                break
            kind, rid = ref["type"], ref["id"]
            if (kind, rid) in seen or len(seen) >= 8:
                errors.append("cyclic_or_deep_evidence")
                continue
            row = self._reason_row(kind, rid, namespace)
            if not row:
                errors.append("missing_or_foreign_evidence")
                continue
            if retired.blocked(kind, row) or not self._eligible(row, kind):
                errors.append("ineligible_or_retired_evidence")
                continue
            source = row.get("user_content", "") if kind == "turn" else row.get("content", "")
            quote = ref.get("quote", "")
            if quote and quote not in source:
                errors.append("quote_mismatch")
                continue
            # Unauthenticated text remains a pointer, not independent proof.
            proof = False
            if kind == "message" and _verified(row):
                extracted = _extract(row)
                proof = any(_key(p["content"]) == _key(content) and p["certainty"] == certainty for p in extracted)
                # A complete source statement can also be stored verbatim.
                proof = proof or (bool(extracted) and _key(content) == _key(source) and certainty == "explicit")
            elif kind == "memory":
                meta = _meta(row)
                # Direct durable operator/tool memories stay usable. Derived
                # memories must prove their own origin and cannot bootstrap it.
                derived = bool(meta.get("premises") or meta.get("proposal_id") or row.get("source") in {"review_queue", "triage_review_queue", "dream_cycle"})
                if (_legacy()._memory_warning(row) or rid in disputed
                        or self._statement_disputed(statements, namespace, source, meta.get("premises"))):
                    proof = False
                elif not derived:
                    proof = _key(content) == _key(source) and certainty == "explicit"
                elif meta.get("premises"):
                    _, e, supported = self._validate_evidence(meta["premises"], namespace, content=source, certainty=meta.get("certainty", "explicit"), seen=seen | {(kind, rid)}, budget=budget, retirement=retirement, disputes=disputes)
                    proof = supported and not e and _key(content) == _key(source) and certainty == "explicit"
            elif kind == "conclusion":
                meta = _meta(row)
                _, e, supported = self._validate_evidence(meta.get("premises"), namespace, content=source, certainty=meta.get("certainty", "unspecified"), seen=seen | {(kind, rid)}, budget=budget, retirement=retirement, disputes=disputes)
                proof = (supported and not e and not meta.get("review_required", True)
                         and _key(content) == _key(source) and certainty == meta.get("certainty"))
            # A proposal, turn or generated representation is auditable context,
            # never proof merely because its metadata labels it explicit.
            valid.append(ref)
            supports.append(proof)
        supported = bool(valid) and not errors and all(supports)
        return valid, errors, supported and not self._statement_disputed(statements, namespace, content, valid)

    def add_conclusion(self, content, namespace="default", session_id="", peer_id="", scope="workspace", confidence=0.7,
                       metadata=None, *, certainty="", premises=None, support_summary="", caveats="", supersedes="",
                       extraction_method="", review_required=None):
        legacy = _legacy()
        namespace = self._reason_namespace(namespace)
        raw_premises = premises if premises is not None else (metadata or {}).get("premises", [])
        meta = legacy._normalize_conclusion_metadata(metadata, certainty=certainty, premises=premises,
                support_summary=support_summary, caveats=caveats, supersedes=supersedes,
                extraction_method=extraction_method, review_required=review_required)
        for key in ("owner_attested", "author_attested", "verified", "confirmation_verified", "attribution"):
            meta.pop(key, None)
        target = meta.get("supersedes")
        raw_target = supersedes or (metadata or {}).get("supersedes", "")
        if target and (not isinstance(raw_target, str) or raw_target != target):
            raise ValueError("invalid supersession reference")
        if target and not self._reason_row("conclusion", target, namespace):
            raise ValueError("superseded conclusion must exist in the same namespace")
        for field in ("contradicts", "conflicts_with"):
            links = meta.get(field, [])
            if not isinstance(links, list) or len(links) > 20:
                raise ValueError("invalid conflict references")
            for ref in links:
                if not self._reason_row("conclusion", ref, namespace):
                    raise ValueError("conflicting conclusion must exist in the same namespace")
        refs, errors, proof = self._validate_evidence(raw_premises, namespace, content=content, certainty=meta["certainty"])
        meta["premises"] = refs
        meta["evidence_integrity"] = {"valid": not errors, "supported": proof, "errors": errors}
        meta["recall_blocked"] = any(e in errors for e in ("ineligible_or_retired_evidence", "missing_or_foreign_evidence", "retirement_window_exceeded"))
        meta["confirmation_status"] = "source_reported" if proof else "unverified"
        meta["review_required"] = bool(meta.get("review_required", False) or not proof or meta["certainty"] not in {"explicit", "deductive"})
        if not proof:
            meta["caveats"] = (str(meta.get("caveats", "")) + " Evidence has not established this claim; human review required.").strip()
        # Only pass normalized metadata: legacy keyword overrides could undo it.
        row = super().add_conclusion(content, namespace, session_id, peer_id, scope, confidence, metadata=meta)
        if target:
            self.update_conclusion_status(target, "archived")
        for ref in set(meta.get("contradicts", []) + meta.get("conflicts_with", [])):
            self._mark_conflict(ref, row["id"], namespace)
        # Only explicit identity slots, not a general semantic classifier.
        slot = re.fullmatch(r"The user's (.+?) is (.+?)[.!]?", str(content), re.I)
        if slot:
            speaker = self._claim_author(row)
            # Use the existing active FTS index for the property, not a
            # ranked window. Recheck exact slot and live message identity:
            # Porter stemming and peer IDs alone cannot establish a match.
            phrase = '"' + ("The user's " + slot[1] + " is").replace('"', '""') + '"'
            with self._lock, self._connect() as conn:
                candidates = conn.execute("""SELECT c.* FROM conclusions_fts AS f
                    JOIN conclusions AS c ON c.id=f.id
                    WHERE conclusions_fts MATCH ? AND c.namespace=? AND c.status='active'""",
                    (phrase, namespace)).fetchall()
            for candidate in candidates:
                other = dict(candidate)
                match = re.fullmatch(r"The user's (.+?) is (.+?)[.!]?", other["content"], re.I)
                if (other["id"] != row["id"] and other["status"] == "active" and match
                        and _key(match[1]) == _key(slot[1]) and _key(match[2]) != _key(slot[2])
                        and (not speaker or self._claim_author(other) in (None, speaker))):
                    self._mark_conflict(other["id"], row["id"], namespace)
        self._invalidate_representations(namespace)
        stored = self._reason_row("conclusion", row["id"], namespace)
        return self._assess_conclusion(stored) if stored else row

    def _mark_conflict(self, left, right, namespace):
        with self._lock, self._connect() as conn:
            for rid, other in ((left, right), (right, left)):
                row = conn.execute("SELECT * FROM conclusions WHERE id=? AND namespace=?", (rid, namespace)).fetchone()
                if row:
                    meta = _meta(dict(row))
                    meta["review_required"] = True
                    meta["conflicts_with"] = sorted(set(meta.get("conflicts_with", [])) | {other})[:20]
                    conn.execute("UPDATE conclusions SET metadata=? WHERE id=? AND namespace=?", (json.dumps(meta), rid, namespace))

    def _invalidate_representations(self, namespace):
        # Do not retain stale text in a card after forgetting a premise. Cards
        # are disposable indexes, not original evidence. Rebuild is explicit.
        with self._lock, self._connect() as conn:
            self._invalidate_cards_locked(conn, namespace)

    @staticmethod
    def _invalidate_cards_locked(conn, namespace):
        conn.execute("UPDATE representations SET content='Derived context invalidated; rebuild required.', source_count=0, metadata=? WHERE namespace=?",
                     (json.dumps({"source": "reasoning", "invalidated": True}), namespace))

    def update_conclusion_status(self, conclusion_id, status="archived"):
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT namespace FROM conclusions WHERE id=?", (conclusion_id,)).fetchone()
        if row:
            self._reason_namespace(row["namespace"])
        with self.atomic():
            result = super().update_conclusion_status(conclusion_id, status)
            # An explicit retirement always supersedes automatic invalidation.
            meta = _meta(result)
            if meta.pop('invalidated_by_edit', None) is not None:
                result['metadata'] = json.dumps(meta)
                with self._connect() as conn:
                    conn.execute('UPDATE conclusions SET metadata=? WHERE id=?', (result['metadata'], conclusion_id))
            if row:
                self._invalidate_representations(row["namespace"])
            return result

    def update_memory(self, memory_id, *, content=None, status=None, memory_type=None, importance=None, confidence=None):
        old = self.get_memory(memory_id)
        if old:
            self._reason_namespace(old["namespace"])
        return super().update_memory(memory_id, content=content, status=status, confidence=confidence,
                                     importance=importance, memory_type=memory_type)

    def _memory_updated_locked(self, conn, old, content):
        namespace, mid = old["namespace"], old["id"]
        self._invalidate_cards_locked(conn, namespace)
        if content is None or content == old["content"]:
            return
        prior = _meta(old)
        proposal = prior.get("proposal_id") if old.get("source") == "review_queue" else None
        # Approval and attribution apply to the original wording only. Keep
        # storage guard and lifecycle restrictions, not the old evidence.
        meta = dict(prior)
        for key in ("proposal_id", "manual_review", "owner_attested", "author_attested", "verified",
                    "confirmation_verified", "attribution", "certainty", "reasoning_type", "support_summary",
                    "caveats", "extraction_method", "evidence", "message_id", "conclusion_id"):
            meta.pop(key, None)
        meta.update(pending_review=True, review_required=True, confirmation_status="unverified",
                    provenance={"origin": "correction", "verified_user": False}, premises=[],
                    evidence_integrity={"valid": False, "supported": False, "errors": ["missing_evidence"]})
        conn.execute("UPDATE memories SET metadata=? WHERE id=? AND namespace=?", (json.dumps(meta), mid, namespace))
        # Approved sibling claims cite the original message, not the memory.
        # Keep their message links as tombstones to prevent re-extraction.
        rows = conn.execute("""SELECT id, content, metadata, status FROM conclusions WHERE namespace=?
                               AND (instr(metadata, ?) OR (content=? AND ? IS NOT NULL))""",
                            (namespace, mid, old["content"], proposal if isinstance(proposal, str) else None)).fetchall()
        for row in rows:
            claim = _meta(dict(row))
            refs = claim.get('premises') or []
            direct = [p for p in refs if p["type"] == "memory" and p["id"] == mid]
            sibling = proposal and claim.get("proposal_id") == proposal and row["content"] == old["content"]
            if not direct and not sibling:
                continue
            # A historical quote cannot be validated against the new wording.
            if direct:
                claim["premises"] = [p for p in refs if p not in direct]
                claim["corrected_memory_id"] = mid
            claim.update(review_required=True, recall_blocked=True, confirmation_status="unverified",
                         evidence_integrity={"valid": False, "supported": False, "errors": ["source_corrected"]})
            if row['status'] == 'active':
                claim['invalidated_by_edit'] = mid
            conn.execute("UPDATE conclusions SET status=CASE WHEN status='active' THEN 'archived' ELSE status END, metadata=?, updated_at=? WHERE id=? AND namespace=?",
                         (json.dumps(claim), _legacy()._now(), row["id"], namespace))
            conn.execute("DELETE FROM conclusions_fts WHERE id=?", (row["id"],))

        # Never silently promote an unsupported proposal after losing its
        # premise. Preserve the audit record and unrelated evidence links.
        for table in ('review_queue', 'memories'):
            for row in conn.execute(f'SELECT id, metadata FROM {table} WHERE namespace=? AND instr(metadata, ?)',
                                    (namespace, mid)):
                data = _meta(dict(row))
                refs = data.get('premises') or []
                kept = [p for p in refs if not (isinstance(p, dict) and p.get('type') == 'memory' and p.get('id') == mid)]
                if len(kept) == len(refs):
                    continue
                data.update(premises=kept, corrected_memory_id=mid, review_required=True,
                            confirmation_status='unverified', recall_blocked=True,
                            evidence_integrity={'valid': False, 'supported': False, 'errors': ['source_corrected']})
                conn.execute(f'UPDATE {table} SET metadata=? WHERE id=? AND namespace=?',
                             (json.dumps(data), row['id'], namespace))

    def _assess_conclusion(self, row):
        row = dict(row)
        meta = _meta(row)
        for key in ("owner_attested", "author_attested", "verified", "confirmation_verified", "attribution"):
            meta.pop(key, None)
        refs, errors, proof = self._validate_evidence(meta.get("premises"), row["namespace"], content=row["content"], certainty=meta.get("certainty", "unspecified"), seen={("conclusion", row["id"])})
        _, retired_text, overflow = self._retired_evidence(row["namespace"])
        if overflow or _key(row["content"]) in retired_text:
            errors.append("ineligible_or_retired_evidence")
        prior_errors = meta.get("evidence_integrity", {}).get("errors", []) if isinstance(meta.get("evidence_integrity"), dict) else []
        errors = sorted(set(errors) | {e for e in prior_errors if isinstance(e, str)})
        proof = proof and not errors
        meta["premises"] = refs
        meta["evidence_integrity"] = {"valid": not errors, "supported": proof, "errors": errors}
        meta["review_required"] = bool(meta.get("review_required", True) or not proof or meta.get("conflicts_with") or meta.get("contradicts") or meta.get("recall_blocked"))
        authors = []
        for ref in refs:
            source = self._reason_row(ref["type"], ref["id"], row["namespace"])
            if source and _verified(source):
                authors.append(_meta(source)["provenance"]["author_id"])
        # Authenticated author does not imply namespace-owner attestation.
        meta["confirmation_status"] = "source_reported" if proof else "unverified"
        meta["attribution"] = {"kind": "author_attested" if proof and authors else "source_reported" if proof else "inferred_or_unverified", "author_ids": sorted(set(authors))}
        row["metadata"] = json.dumps(meta)
        return row

    def search_conclusions(self, query, namespace="default", limit=8):
        namespace = self._reason_namespace(namespace)
        rows = super().search_conclusions(query, namespace, _bound(limit, 8))
        result = []
        for row in rows:
            if not self._eligible(row, "conclusion") or _meta(row).get("recall_blocked"):
                continue
            checked = self._assess_conclusion(row)
            errors = _meta(checked)["evidence_integrity"]["errors"]
            # Retired/missing premises must not leak forgotten content, even as
            # a caveated claim. Unsupported surviving claims remain inspectable.
            if any(e in errors for e in ("ineligible_or_retired_evidence", "missing_or_foreign_evidence", "retirement_window_exceeded")):
                continue
            result.append(checked)
        return result

    def search_memories(self, query, namespace="default", limit=8, include_archived=False, update_usage=True):
        namespace = self._reason_namespace(namespace)
        if include_archived:
            # Archived rows are intentionally absent from the active FTS index.
            # Explicit historical inspection therefore uses the audit surface.
            rows = [r for r in self.list_memories(namespace, "all", min(_bound(limit, 8), 25), query)
                    if r.get("status") != "deleted"]
        else:
            rows = super().search_memories(query, namespace, limit, False, update_usage)
        result = []
        _, retired_text, overflow = self._retired_evidence(namespace)
        disputed, statements = self._disputed_sources(namespace)
        for row in rows:
            meta = _meta(row)
            if not include_archived and (row["id"] in disputed or self._statement_disputed(
                    statements, namespace, row["content"], meta.get("premises"))):
                continue
            if not include_archived and (overflow or meta.get('recall_blocked') or retired_text.memory_blocked(row)):
                continue
            candidate = {**row, "status": "active"} if include_archived and row.get("status") == "archived" else row
            if not self._eligible(candidate, "memory"):
                continue
            if meta.get("premises"):
                _, errors, proof = self._validate_evidence(meta["premises"], row["namespace"], content=row["content"], certainty=meta.get("certainty", "explicit"))
                if errors or not proof:
                    continue
            elif not (meta.get("manual_review") or meta.get("pending_review")) and (meta.get("proposal_id") or row.get("source") in {"review_queue", "triage_review_queue", "dream_cycle"}):
                continue
            policy = getattr(self, "_access_policy", None)
            if policy and not policy.admin and namespace in policy.read_only_namespaces:
                # Fact-only grants cannot disclose the provenance needed to
                # disambiguate a personal statement, even via a rendered line.
                if _legacy()._memory_warning(row) or _personal(row['content']):
                    continue
            result.append(row)
        return result

    def search_context_memories(self, query, namespace="default", limit=8):
        namespace = self._reason_namespace(namespace)
        return self._context_memories(query, namespace, limit)[0]

    def _context_memories(self, query, namespace, limit, *, has_conclusions=False):
        """Return prompt-safe rows and the same speaker decision for conclusions."""
        rows = self.search_memories(query, namespace, limit, update_usage=False)
        policy = getattr(self, '_access_policy', None)
        if policy and not policy.admin and namespace in policy.read_only_namespaces:
            return rows, False  # Never attach speaker identities to shared facts.
        if not has_conclusions and not any(_personal(r['content']) or _meta(r).get('premises') for r in rows):
            return rows, False
        if not self._multiple_speakers(namespace):
            return rows, False
        result = []
        for row in rows:
            speaker = self._claim_author(row)
            if speaker:
                row = {**row, 'attribution': {'author_ids': [speaker]}}
            elif _personal(row['content']):
                continue
            result.append(row)
        return result, True

    def search_messages(self, query, namespace="default", limit=8):
        namespace = self._reason_namespace(namespace)
        rows = super().search_messages(query, namespace, limit)
        retired, _, _ = self._retired_evidence(namespace)
        return [r for r in rows if not retired.blocked("message", r) and self._eligible(r, "message")]

    def search_turns(self, query, namespace="default", limit=6):
        namespace = self._reason_namespace(namespace)
        rows = super().search_turns(query, namespace, limit)
        retired, _, _ = self._retired_evidence(namespace)
        return [r for r in rows if not retired.blocked("turn", r) and self._eligible(r, "turn")]

    def _multiple_speakers(self, namespace):
        # Keep single-speaker wording compatible. A narrow query or limit=1
        # must not make a shared namespace look like a single-speaker one.
        first = None
        with self._lock, self._connect() as conn:
            for record in conn.execute("SELECT role, metadata FROM messages WHERE namespace=? AND role='user'",
                                       (namespace,)):
                message = dict(record)
                if _verified(message):
                    speaker = _meta(message)["provenance"]["author_id"]
                    if first is not None and speaker != first:
                        return True
                    first = speaker
        return False

    def reason_context(self, query, namespace="default", limit=8):
        legacy = _legacy()
        namespace = self._reason_namespace(namespace)
        limit = min(_bound(limit, 8), 20)
        rows = self.search_conclusions(query, namespace, max(limit * 2, 8))
        ranked = [{**legacy._format_reasoned_item(r), "attribution": _meta(r)["attribution"]} for r in rows]
        ranked.sort(key=lambda r: (not r["review_required"], r["rank"], r["id"]), reverse=True)
        ranked = ranked[:limit]
        memories, shared = self._context_memories(query, namespace, limit, has_conclusions=bool(ranked))
        messages = self.search_messages(query, namespace, min(5, limit))
        turns = self.search_turns(query, namespace, min(5, limit))
        # Approval creates both a conclusion and a durable memory. Keep both
        # evidence records, but budget the fact only once per speaker.
        known = {}
        claims = [r for r in ranked if not r['review_required'] and r['certainty'] in {'explicit', 'deductive'}]
        claims.extend(m for m in memories if not legacy._memory_warning(m))
        for row in claims:
            authors = tuple(row.get('attribution', {}).get('author_ids', []))
            if shared and len(authors) != 1 and _personal(row['content']):
                continue
            key = (authors if shared else (), _key(row['content']))
            known.setdefault(key, legacy._context_content(row) if shared else row['content'])
        caveats = [("Review required: " if r["review_required"] else "") + r["caveats"] for r in ranked][:limit]
        if self._retired_evidence(namespace)[2]:
            caveats.insert(0, 'Retirement index incomplete; recall paused until repair.')
        return {"namespace": namespace, "query": query, "read_only": True, "ranked_context": ranked,
                "what_we_know": list(known.values())[:limit], "why": [r["support_summary"] for r in ranked if not r["review_required"]][:limit],
                "caveats": caveats[:limit],
                "evidence": [{"conclusion_id": r["id"], **p} for r in ranked for p in r["evidence"]][:max(limit*2, 6)],
                "memories": memories, "messages": messages, "turns": turns}

    def graph_context(self, query, namespace="default", limit=8):
        context = self.reason_context(query, namespace, limit)
        return {"namespace": context["namespace"], "memories": context["memories"],
                "conclusions": self.search_conclusions(query, namespace, limit),
                "messages": context["messages"], "turns": context["turns"]}

    def _claim_author(self, row):
        """Resolve a single authenticated speaker, not a caller-provided label."""
        speaker = None
        for ref in _legacy()._normalize_premises(_meta(row).get("premises", [])):
            if ref["type"] != "message":
                return None
            source = self._reason_row("message", ref["id"], row["namespace"])
            if not source or not _verified(source):
                return None
            author = _meta(source)["provenance"]["author_id"]
            if speaker and speaker != author:
                return None
            speaker = author
        return speaker

    def _claim_exists(self, namespace, content, speaker):
        # Keep the exact lookup beyond the recent normalization window.
        # Unknown attribution remains conservative, including imported claims.
        with self.atomic(), self._connect() as conn:
            candidates = conn.execute("SELECT namespace, metadata FROM conclusions WHERE namespace=? AND lower(content)=lower(?)",
                                      (namespace, content))
            for candidate in candidates:
                if self._claim_author(dict(candidate)) in (None, speaker):
                    return True
        return False

    def extract_conclusions(self, namespace="default", session_id="", peer_id="", limit=24, dry_run=False):
        namespace = self._reason_namespace(namespace)
        with self._reasoning_lease(namespace):
            if session_id:
                session_id = self._resolve_session_reference(session_id, namespace)
            rows = self._reason_rows("messages", namespace, _bound(limit), session_id=session_id, peer_id=peer_id)
            retired, texts, overflow = self._retired_evidence(namespace)
            existing = {}
            for claim in self._reason_rows("conclusions", namespace):
                existing.setdefault(_key(claim["content"]), []).append(claim)
            proposals, created, seen = [], [], set()
            skipped = 0
            for row in reversed(rows):
                if retired.blocked("message", row) or not self._eligible(row, "message"):
                    continue
                for proposal in _extract(row):
                    text = _key(proposal["content"])
                    speaker = _meta(row)["provenance"]["author_id"]
                    key = (speaker, text)
                    if (text in texts or key in seen
                            or any(self._claim_author(r) in (None, speaker) for r in existing.get(text, ()))
                            or self._claim_exists(namespace, proposal["content"], speaker)):
                        skipped += 1
                        continue
                    seen.add(key)
                    proposals.append(proposal)
                    if not dry_run:
                        created.append(self.add_conclusion(**proposal, namespace=namespace, extraction_method="deterministic", metadata={"source": "extract_conclusions", "extractor_version": "integrity_v1"}))
            return {"namespace": namespace, "session_id": session_id, "peer_id": peer_id, "inspected_messages": len(rows),
                    "proposed_conclusions": len(proposals), "created_conclusions": len(created), "skipped_duplicates": skipped,
                    "dry_run": bool(dry_run), "proposals": proposals, "conclusions": created}

    def build_representation(self, namespace="default", peer_id="", kind="peer_context", limit=12):
        namespace = self._reason_namespace(namespace)
        with self._reasoning_lease(namespace):
            selected = []
            limit = _bound(limit, 12)
            with self.atomic(), self._connect() as conn:
                rows = conn.execute("""SELECT * FROM conclusions WHERE namespace=? AND status='active'
                    AND (?='' OR peer_id=? OR scope='workspace') ORDER BY created_at DESC, id DESC""",
                    (namespace, peer_id, peer_id))
                for candidate in rows:
                    row = dict(candidate)
                    if not self._eligible(row, "conclusion"):
                        continue
                    row = self._assess_conclusion(row)
                    if not _meta(row)["review_required"]:
                        selected.append(row)
                        if len(selected) == limit:
                            break
            content = "\n".join("- " + _legacy()._context_content({**r, 'attribution': _meta(r)['attribution']})
                                for r in selected) or "No verified active conclusions yet."
            from .security import memory_guard
            if memory_guard(content, namespace=namespace, memory_type="fact").get("quarantine"):
                content, selected = "Derived context requires review.", []
            ts = _legacy()._now()
            refs = [{"type": "conclusion", "id": r["id"]} for r in selected]
            meta = json.dumps({"source": "build_representation", "premises": refs, "review_required": False})
            with self._lock, self._connect() as conn:
                existing = conn.execute("SELECT id FROM representations WHERE namespace=? AND peer_id=? AND kind=?", (namespace, peer_id, kind)).fetchone()
                rid = existing[0] if existing else "repr_" + uuid.uuid4().hex[:12]
                conn.execute("INSERT INTO representations(id,namespace,peer_id,kind,content,source_count,created_at,updated_at,metadata) VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET content=excluded.content,source_count=excluded.source_count,updated_at=excluded.updated_at,metadata=excluded.metadata", (rid, namespace, peer_id, kind, content, len(selected), ts, ts, meta))
                return dict(conn.execute("SELECT * FROM representations WHERE id=?", (rid,)).fetchone())

    def dream_cycle(self, namespace="default", peer_id="", limit=24):
        namespace = self._reason_namespace(namespace)
        with self._reasoning_lease(namespace):
            # Dream uses the same conservative extractor; no generalization from
            # repeated agent text. Every result still cites its source message.
            result = self.extract_conclusions(namespace, peer_id=peer_id, limit=limit)
            rows = self._reason_rows("messages", namespace, _bound(limit), peer_id=peer_id)
            retired, texts, overflow = self._retired_evidence(namespace)
            groups = {}
            for row in reversed(rows):
                if (overflow or retired.blocked("message", row)
                        or not self._eligible(row, "message") or not _extract(row)):
                    continue
                identity = (_meta(row)["provenance"]["author_id"], row.get("session_id") or "", row.get("peer_id") or "")
                groups.setdefault(identity, []).append(row)
            created = list(result["conclusions"])
            dreamed = 0
            for (speaker, session, peer), cluster in groups.items():
                if len(cluster) < 2:
                    continue
                dreamed += len(cluster)
                pattern = _legacy()._dream_conclusion_text(cluster)
                if _key(pattern) not in texts and not self._claim_exists(namespace, pattern, speaker):
                    created.append(self.add_conclusion(pattern, namespace, session_id=session, peer_id=peer,
                        scope="peer" if peer else "workspace", certainty="inductive", confidence=.62,
                        premises=[{"type": "message", "id": r["id"], "quote": r["content"][:180]} for r in cluster[-10:]],
                        extraction_method="dream_cycle", review_required=True,
                        support_summary="Local recurring-message pattern; not an independently established fact.",
                        caveats="Inductive summary of authenticated source statements; requires human review.", metadata={"source": "dream_cycle"}))
            card = self.build_representation(namespace, peer_id, "dream_context" if peer_id else "workspace_dream", 16)
            return {"namespace": namespace, "peer_id": peer_id, "inspected_messages": result["inspected_messages"],
                    "dreamed_messages": dreamed, "created_conclusions": len(created),
                    "conclusions": created, "representation": card}

    def cleanup_noise(self, namespace="default"):
        namespace = self._reason_namespace(namespace)
        with self._reasoning_lease(namespace):
            result = super().cleanup_noise(namespace)
            self._invalidate_representations(namespace)
            return result

    def cleanup_memory_hygiene(self, namespace="default", *, dry_run=True):
        namespace = self._reason_namespace(namespace)
        with self._reasoning_lease(namespace):
            result = super().cleanup_memory_hygiene(namespace, dry_run=dry_run)
            if not dry_run:
                self._invalidate_representations(namespace)
            return result

    def self_maintain(self, namespace="default", assistant_handle="default", limit=48):
        namespace = self._reason_namespace(namespace)
        with self._reasoning_lease(namespace):
            # Preserve the legacy cleanup result keys without silently archiving
            # or rejecting originals. Previews have independent bounded windows.
            cleanup = {"namespace": namespace, "rejected": 0, "archived": 0, "deleted_representations": 0,
                       "dry_run": True, "retention_preview": self.retention_preview(namespace, limit=200),
                       "review_preview": self.triage_review_queue(namespace, limit=100, dry_run=True)}
            assistant = self.upsert_peer(assistant_handle, namespace, role="assistant", metadata={"source": "self_maintain"})
            workspace = self.dream_cycle(namespace, limit=limit)
            peer = self.dream_cycle(namespace, assistant["id"], limit)
            result = {"namespace": namespace, "assistant_peer_id": assistant["id"], "cleanup": cleanup, "workspace_dream": workspace, "peer_dream": peer}
            self.record_auto_dream(namespace, {"created_conclusions": workspace["created_conclusions"] + peer["created_conclusions"]})
            return result

    def review_proposal(self, proposal_id, action):
        action = (action or "").lower()
        if action not in {"approve", "reject"}:
            raise ValueError("action must be approve or reject")
        with self._lock, self._connect() as conn:
            raw = conn.execute("SELECT * FROM review_queue WHERE id=?", (proposal_id,)).fetchone()
        if not raw:
            raise ValueError("proposal not found")
        row = dict(raw)
        self._reason_namespace(row["namespace"])
        with self._reasoning_lease(row["namespace"]), self.atomic():
            if action != "approve":
                return super().review_proposal(proposal_id, action)
            # Re-read after locking: two concurrent reviews cannot approve the
            # same stale pending snapshot twice.
            row = self._reason_row("proposal", proposal_id, row["namespace"])
            if not row or row["status"] != "pending" or not self._eligible(row, "proposal"):
                raise ValueError("only an eligible pending proposal can be approved")
            meta = _meta(row)
            if meta.get('recall_blocked'):
                raise ValueError('proposal has invalid or retired supporting evidence')
            refs, errors, proof = self._validate_evidence(meta.get("premises"), row["namespace"], content=row["content"], certainty=meta.get("certainty", "unspecified"))
            if meta.get("premises") and errors:
                raise ValueError("proposal has invalid or retired supporting evidence")
            proof = (proof and not meta.get("review_required") and meta.get("certainty") in {"explicit", "deductive"}
                     and meta.get("provenance", {}).get("origin") != "imported")
            # Explicit manual review remains ordinary scoped CRUD. It may accept
            # a source-reported fact without inventing independent proof. Only
            # automated triage requires verified entailment to approve.
            memory_meta = {"proposal_id": proposal_id, "premises": refs, "certainty": meta.get("certainty", "unspecified"), "manual_review": True, "review_required": not proof, "confirmation_status": "source_reported"}
            memory = self.add_memory(row["content"], namespace=row["namespace"], memory_type=row["proposed_type"], source="review_queue", source_session=row.get("source_session") or "", confidence=row["confidence"], importance=0.65, metadata=memory_meta)
            conclusion = self.add_conclusion(row["content"], namespace=row["namespace"], certainty=meta.get("certainty", "unspecified"), premises=refs, metadata={"proposal_id": proposal_id}, extraction_method="manual", review_required=not proof)
            with self._lock, self._connect() as conn:
                changed = conn.execute("UPDATE review_queue SET status='approved',reviewed_at=? WHERE id=? AND namespace=? AND status='pending'", (_legacy()._now(), proposal_id, row['namespace']))
                if changed.rowcount != 1:
                    raise ValueError('proposal was not approved exactly once')
            return {**row, "status": "approved", "memory": memory, "conclusion": conclusion}

    def triage_review_queue(self, namespace="default", limit=50, dry_run=True):
        namespace = self._reason_namespace(namespace)
        with self._reasoning_lease(namespace):
            rows = self.list_proposals(namespace, "pending", min(_bound(limit, 50), 100))
            decisions, promoted, rejected, kept, memories, conclusions = [], [], [], [], [], []
            seen = set()
            for row in rows:
                meta = _meta(row)
                _, errors, proof = self._validate_evidence(meta.get("premises"), namespace, content=row["content"], certainty=meta.get("certainty", "unspecified"))
                eligible = (proof and not errors and self._eligible(row, "proposal") and not meta.get("review_required")
                            and meta.get("provenance", {}).get("origin") != "imported"
                            and meta.get("certainty") == "explicit" and float(row.get("confidence") or 0) >= 0.65)
                with self._lock, self._connect() as conn:
                    duplicate = conn.execute("SELECT 1 FROM memories WHERE namespace=? AND status='active' AND lower(content)=lower(?) LIMIT 1", (namespace, row["content"])).fetchone()
                key = _key(row["content"])
                if duplicate or key in seen:
                    action, reason = "reject", "duplicate_active_or_pending_claim"
                elif _legacy()._noise_regex().fullmatch(row["content"]):
                    action, reason = "reject", "explicit_machine_probe"
                else:
                    action = "promote" if eligible else "keep_review"
                    reason = "verified_matching_evidence" if eligible else "unestablished_or_review_required_evidence"
                seen.add(key)
                decisions.append({"id": row["id"], "action": action, "reason": reason, "content": row["content"], "certainty": meta.get("certainty", "unspecified"), "confidence": row["confidence"], "proposed_type": row["proposed_type"]})
                if not dry_run and action == "promote":
                    result = self.review_proposal(row["id"], "approve")
                    promoted.append(row["id"])
                    memories.append(result["memory"])
                    conclusions.append(result["conclusion"])
                elif not dry_run and action == "reject":
                    self.review_proposal(row["id"], "reject")
                    rejected.append(row["id"])
                elif not dry_run:
                    kept.append(row["id"])
            return {"namespace": namespace, "dry_run": bool(dry_run), "inspected": len(rows), "would_promote": sum(d["action"] == "promote" for d in decisions),
                    "would_reject": sum(d["action"] == "reject" for d in decisions), "would_keep_review": sum(d["action"] == "keep_review" for d in decisions), "promoted": promoted, "rejected": rejected, "kept_review": kept,
                    "created_memories": memories, "created_conclusions": conclusions, "decisions": decisions}

    def retention_preview(self, namespace="default", *, limit=200):
        """Additive operator preview; no raw evidence purge or automatic expiry.

        Retired rows are intentional tombstones. Removing them without an
        independent durable suppression ledger could resurrect forgotten claims.
        """
        namespace = self._reason_namespace(namespace)
        rows = self._reason_rows("conclusions", namespace, limit)
        return {"namespace": namespace, "dry_run": True, "inspected": len(rows),
                "retired_conclusion_ids": [r["id"] for r in rows if r["status"] != "active"],
                "purge_supported": False, "reason": "Retain tombstones and original evidence; no automatic destructive retention."}
