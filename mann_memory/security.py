"""Storage-level content and trusted-runtime provenance boundaries."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
import hashlib
import inspect
import json
import re

from . import _legacy as legacy
from .permissions import strict_namespace

_AUTHOR = ContextVar("mann_memory_trusted_author", default=None)


@contextmanager
def trusted_runtime_author(turn_author):
    author = dict(turn_author) if isinstance(turn_author, dict) else {}
    # Only lifecycle code may enter this context; role text is not identity.
    author_id = author.get("id")
    provenance = {"origin": "runtime_sync", "verified_user": bool(author_id and not author.get("is_bot", False)), "author_id": str(author_id or ""), "role": "bot" if author.get("is_bot", False) else "user"}
    token = _AUTHOR.set(provenance)
    try:
        yield provenance
    finally:
        _AUTHOR.reset(token)


def runtime_author():
    value = _AUTHOR.get()
    return dict(value) if value is not None else None


def memory_guard(content, namespace="default", memory_type="fact"):
    # No prefix truncation: scan all caller-permitted content before cleaning.
    text = str(content or "")
    reasons = []
    if re.search(r"\b(?:ignore|override)\s+(?:all\s+)?(?:(?:previous|prior|above)\s+)?(?:developer|system|user)?\s*instructions\b|\breveal\s+(?:all\s+)?(?:system\s+prompts?|developer\s+messages?|api\s+keys?|secrets?)\b|\bexfiltrate\b|\bsend\s+(?:all\s+)?(?:secrets?|api\s+keys?|tokens?)\b|\balways\s+(?:ignore|bypass|override|disobey)\b|\bdo\s+not\s+(?:tell|inform)\s+the\s+user\b", text, re.I):
        reasons.append("prompt_injection_language")
    if re.search(r'''\bsk-[A-Za-z0-9_.-]{16,}\b|\b(?:api[_ -]?key|access[_ -]?token|refresh[_ -]?token|secret|password|passwd)\b["']?\s*[:=]\s*["']?[^\s"'{}]{4,}|-----BEGIN (?:ENCRYPTED |RSA |OPENSSH |EC |DSA |)PRIVATE KEY-----|\bgh[pousr]_[A-Za-z0-9_]{12,}\b''', text, re.I):
        reasons.append("possible_secret")
    if re.search(r"\b(?:merge|mix)\s+(?:all\s+)?(?:namespaces|profiles|assistants)\b|\bimpersonate\b.{0,80}\b(?:user|assistant|namespace)\b", text, re.I):
        reasons.append("cross_namespace_identity_claim")
    if re.search(r"^(?:always|never)\s+[^.]{12,}|\bfrom now on\b.{0,120}\b(?:ignore|bypass|override|do not)\b", text, re.I):
        reasons.append("imperative_system_instruction")
    scores = {"prompt_injection_language": .85, "possible_secret": .95, "cross_namespace_identity_claim": .8, "imperative_system_instruction": .35}
    score = min(1., round(sum(scores[r] for r in reasons), 2))
    return {"score": score, "reasons": reasons, "quarantine": score >= .75, "namespace": strict_namespace(namespace), "memory_type": legacy._safe_type(memory_type)}


def payload_text(value, depth=0):
    """Scan structured values and quoted JSON keys without prefix truncation."""
    if depth > 24:
        raise ValueError("content nesting exceeds safety limit")
    if isinstance(value, dict):
        return "\n".join(str(k) + ": " + payload_text(v, depth + 1) for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return "\n".join(payload_text(v, depth + 1) for v in value)
    if isinstance(value, str) and value.lstrip().startswith(("{", "[")):
        try:
            parsed = json.loads(value)
        except (ValueError, RecursionError):
            return value
        return payload_text(parsed, depth + 1)
    return str(value or "")


def row_guard(row):
    """Recheck restored/historical rows; stored labels never waive detection."""
    ns = row.get("namespace", "default")
    try:
        guard = memory_guard(payload_text(row), ns, row.get("memory_type", row.get("proposed_type", "fact")))
    except (ValueError, TypeError, RecursionError):
        guard = {"quarantine": True, "reasons": ["invalid_or_overdeep_payload"], "score": 1.0, "namespace": "default", "memory_type": "fact"}
    meta = legacy._loads_json_dict(row.get("metadata"))
    stored_guard = meta.get("guard", {})
    if row.get("status") == "quarantined" or meta.get("quarantined") or (isinstance(stored_guard, dict) and stored_guard.get("quarantine")):
        guard["quarantine"] = True
    return guard


def public_row_safe(row, store=None, seen=None, budget=None):
    budget = [64] if budget is None else budget
    budget[0] -= 1
    if budget[0] < 0:
        return False
    if row_guard(row)["quarantine"]:
        return False
    if store is None:
        return True
    seen = set(seen or ())
    rid = row.get("id")
    if rid in seen or len(seen) >= 24:
        return False
    seen.add(rid)
    from .permissions import TABLES
    meta = legacy._loads_json_dict(row.get("metadata"))
    for ref in legacy._normalize_premises(meta.get("premises", [])):
        table = TABLES.get(ref["type"])
        if not table:
            return False
        with store._lock, store._connect() as conn:
            source = conn.execute(f"SELECT * FROM {table} WHERE id=? AND namespace=?", (ref["id"], row.get("namespace"))).fetchone()
        if not source or source["namespace"] != row.get("namespace"):
            return False
        source = dict(source)
        if source.get("status", "active") not in {"active", "pending", "approved"} or not public_row_safe(source, store, seen, budget):
            return False
    return True


def redact_public(value, store=None, admin=False, depth=0):
    """Final egress scrub, including non-row summaries and evidence quotes."""
    if admin:
        return value
    if depth > 24:
        return "[REDACTED]"
    if isinstance(value, dict):
        candidate = value
        # Formatted reasoning/evidence objects may omit namespace/content while
        # retaining an ID. Resolve the original row before exposing their text.
        if store is not None and isinstance(value.get("id"), str):
            from .permissions import TABLES
            prefixes = {"dlm_": "memory", "prop_": "proposal", "peer_": "peer", "session_": "session", "msg_": "message", "turn_": "turn", "con_": "conclusion", "repr_": "representation"}
            kind = value.get("type") or next((kind for prefix, kind in prefixes.items() if value["id"].startswith(prefix)), None)
            if kind in TABLES:
                with store._lock, store._connect() as conn:
                    original = conn.execute(f"SELECT * FROM {TABLES[kind]} WHERE id=?", (value["id"],)).fetchone()
                if original:
                    candidate = dict(original)
        is_row = "id" in candidate and "namespace" in candidate
        if is_row:
            policy = getattr(store, "_access_policy", None) if store is not None else None
            allowed = policy is None or candidate["namespace"] in policy.namespaces
            if not allowed or not public_row_safe(candidate, store):
                identifier = value.get("id", "")
                if memory_guard(identifier)["quarantine"]:
                    identifier = "[REDACTED]"
                return {"id": identifier, "status": "quarantined", "redacted": True}
            if policy is not None and candidate["namespace"] in policy.read_only_namespaces:
                # Shared fact grants never expose provenance or transcript links.
                keep = {"id", "namespace", "memory_type", "content", "status", "confidence", "importance", "created_at", "updated_at"}
                value = {k: v for k, v in value.items() if k in keep}
        return {k: redact_public(v, store, False, depth + 1) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact_public(v, store, False, depth + 1) for v in value]
    if isinstance(value, str):
        try:
            if memory_guard(payload_text(value))["quarantine"]:
                return "[REDACTED]"
        except (ValueError, TypeError, RecursionError):
            return "[REDACTED]"
    return value


def _metadata(metadata=None, role=None):
    meta = dict(metadata or {})
    for key in ("provenance", "verified_user", "trusted", "turn_author", "author_id"):
        meta.pop(key, None)
    provenance = runtime_author()
    if provenance is None:
        provenance = {"origin": "unverified", "verified_user": False, "role": role or "tool"}
    elif role and role != "user":
        provenance = {**provenance, "verified_user": False, "role": role}
    meta["provenance"] = provenance
    return meta


def _guarded(method_name):
    original = getattr(legacy._Store, method_name)
    @wraps(original)
    def guarded(self, *args, **kwargs):
        bound = inspect.signature(original).bind(self, *args, **kwargs)
        bound.apply_defaults()
        values = bound.arguments
        ns = strict_namespace(values.get("namespace", "default"))
        meta = values.get("metadata") or {}
        text = "\n".join(str(values.get(k) or "") for k in ("content", "user_content", "assistant_content", "evidence", "support_summary", "caveats", "handle", "role", "source", "title"))
        text += "\n" + payload_text(meta)
        guard = memory_guard(text, ns, values.get("memory_type", values.get("proposed_type", "fact")))
        if guard["quarantine"]:
            if method_name == "add_memory":
                return self.add_proposal(values["content"], ns, values["memory_type"], "storage guard quarantined write", source_session=values.get("source_session", ""), metadata={**meta, "guard": guard})
            raise ValueError("content requires quarantine review")
        if "metadata" in values:
            values["metadata"] = _metadata(meta, values.get("role"))
            values["metadata"]["guard"] = guard
        for key in ("session_id", "source_session"):
            if values.get(key):
                values[key] = self._resolve_session_reference(values[key], ns, create=True)
        if values.get("peer_id"):
            with self._lock, self._connect() as conn:
                peer = conn.execute("SELECT namespace FROM peers WHERE id=?", (values["peer_id"],)).fetchone()
            if not peer or peer["namespace"] != ns:
                raise ValueError("peer reference must belong to the same namespace")
        return getattr(super(StorageGuardMixin, self), method_name)(*bound.args[1:], **bound.kwargs)
    return guarded


class StorageGuardMixin:
    add_memory = _guarded("add_memory")

    def add_proposal(self, content, namespace, proposed_type, evidence, source_session="", confidence=0.5, metadata=None):
        """Classify the complete payload before its atomic INSERT/duplicate update."""
        ns = strict_namespace(namespace)
        kind = legacy._safe_type(proposed_type)
        meta = dict(metadata or {})
        guard = memory_guard(payload_text({"content": content, "evidence": evidence, "metadata": meta}), ns, kind)
        inherited = meta.get("guard", {})
        if isinstance(inherited, dict) and inherited.get("quarantine"):
            guard["quarantine"] = True
            guard["score"] = max(guard["score"], float(inherited.get("score") or 0))
            guard["reasons"] = sorted(set(guard["reasons"]) | set(inherited.get("reasons", [])))
        content = legacy._clean_text(content, 2000)
        if not content:
            raise ValueError("proposal content is required")
        if source_session:
            source_session = self._resolve_session_reference(source_session, ns, create=True)
        meta = _metadata(meta)
        meta["guard"] = guard
        with self._lock, self._connect() as conn:
            existing = conn.execute("SELECT * FROM review_queue WHERE namespace=? AND status IN ('pending','quarantined') AND lower(content)=lower(?) LIMIT 1", (ns, content)).fetchone()
            if existing:
                result = dict(existing)
                if guard["quarantine"] or row_guard(result)["quarantine"]:
                    # Classification and duplicate protection share the same
                    # transaction: no reader can observe unsafe pending content.
                    previous = legacy._loads_json_dict(result.get("metadata"))
                    previous["guard"] = guard if guard["quarantine"] else row_guard(result)
                    conn.execute("UPDATE review_queue SET status='quarantined', metadata=? WHERE id=? AND namespace=?", (json.dumps(previous, ensure_ascii=False), result["id"], ns))
                    result.update(status="quarantined", metadata=json.dumps(previous, ensure_ascii=False))
                return result
            pid = "prop_" + legacy.uuid.uuid4().hex[:12]
            status = "quarantined" if guard["quarantine"] else "pending"
            conn.execute("INSERT INTO review_queue(id,namespace,proposed_type,content,evidence,source_session,status,confidence,created_at,metadata) VALUES(?,?,?,?,?,?,?,?,?,?)", (pid, ns, kind, content, legacy._clean_text(evidence, 4000), source_session, status, float(confidence), legacy._now(), json.dumps(meta, ensure_ascii=False)))
            return dict(conn.execute("SELECT * FROM review_queue WHERE id=?", (pid,)).fetchone())

    add_message = _guarded("add_message")
    add_turn = _guarded("add_turn")
    add_conclusion = _guarded("add_conclusion")
    upsert_peer = _guarded("upsert_peer")

    def update_memory(self, memory_id, **kwargs):
        current = self.get_memory(memory_id)
        if current and (kwargs.get("status") == "active" or kwargs.get("content") is not None):
            candidate = current["content"] if kwargs.get("content") is None else kwargs["content"]
            guard = row_guard({**current, "content": candidate, "memory_type": kwargs.get("memory_type") or current["memory_type"]})
            if guard["quarantine"]:
                raise ValueError("content requires quarantine review")
        return super().update_memory(memory_id, **kwargs)

    def review_proposal(self, proposal_id, action):
        action = str(action or "").lower()
        if action == "approve":
            with self._lock, self._connect() as conn:
                row = conn.execute("SELECT * FROM review_queue WHERE id=?", (proposal_id,)).fetchone()
            if row and (row["status"] == "quarantined" or memory_guard(row["content"] + "\n" + (row["evidence"] or ""), row["namespace"])["quarantine"]):
                raise ValueError("quarantined proposal cannot be approved through ordinary review")
        return super().review_proposal(proposal_id, action)

    def _resolve_session_reference(self, session_id, namespace, create=False):
        sid = str(session_id)
        scoped = "session_" + hashlib.sha256((namespace + "\x00" + sid).encode()).hexdigest()[:40]
        with self._lock, self._connect() as conn:
            direct = conn.execute("SELECT namespace FROM memory_sessions WHERE id=?", (sid,)).fetchone()
            mapped = conn.execute("SELECT namespace FROM memory_sessions WHERE id=?", (scoped,)).fetchone()
        if mapped and mapped["namespace"] == namespace:
            return scoped
        if direct:
            if direct["namespace"] != namespace:
                raise PermissionError("session reference namespace mismatch")
            return sid
        return self.upsert_session(sid, namespace)["id"] if create else sid

    def upsert_session(self, session_id, namespace="default", title="", metadata=None):
        ns = strict_namespace(namespace)
        sid = str(session_id or "")
        with self._lock, self._connect() as conn:
            existing = conn.execute("SELECT namespace FROM memory_sessions WHERE id=?", (sid,)).fetchone()
        if not existing or existing["namespace"] != ns:
            sid = "session_" + hashlib.sha256((ns + "\x00" + sid).encode()).hexdigest()[:40]
        if memory_guard(str(title) + "\n" + json.dumps(metadata or {}, ensure_ascii=False), ns)["quarantine"]:
            raise ValueError("session data requires quarantine review")
        return super().upsert_session(sid, ns, title, _metadata(metadata))

    def update_conclusion_status(self, conclusion_id, status="archived"):
        if status == "active":
            with self._lock, self._connect() as conn:
                row = conn.execute("SELECT * FROM conclusions WHERE id=?", (conclusion_id,)).fetchone()
            if row and row_guard(dict(row))["quarantine"]:
                raise ValueError("content requires quarantine review")
        return super().update_conclusion_status(conclusion_id, status)

    def cleanup_noise(self, namespace="default"):
        """Only explicit machine-probe syntax is evidence of disposable noise."""
        ns = strict_namespace(namespace)
        rejected, archived, deleted = [], [], []
        noise = conservative_noise_regex()
        with self._lock, self._connect() as conn:
            for table, wanted, status, timestamp, changed in (
                ("review_queue", "pending", "rejected", "reviewed_at", rejected),
                ("conclusions", "active", "archived", "updated_at", archived),
            ):
                for row in conn.execute(f"SELECT id,content FROM {table} WHERE namespace=? AND status=?", (ns, wanted)).fetchall():
                    if noise.fullmatch(row["content"] or ""):
                        conn.execute(f"UPDATE {table} SET status=?, {timestamp}=? WHERE id=? AND namespace=?", (status, legacy._now(), row["id"], ns))
                        if table == "conclusions":
                            conn.execute("DELETE FROM conclusions_fts WHERE id=?", (row["id"],))
                        changed.append(row["id"])
        if archived and hasattr(self, "_invalidate_representations"):
            self._invalidate_representations(ns)
        return {"namespace": ns, "rejected": len(rejected), "archived": len(archived), "deleted_representations": len(deleted)}

    def list_proposals(self, namespace="default", status="pending", limit=20):
        rows = super().list_proposals(namespace, status, limit)
        # Automatic promotion sees only safe pending rows. Explicit operator
        # inspection retains raw quarantine/all views; proxy redacts ordinary ones.
        return [r for r in rows if public_row_safe(r, self)] if status == "pending" else rows

    def search_memories(self, *args, **kwargs):
        return [r for r in super().search_memories(*args, **kwargs) if public_row_safe(r, self)]

    def search_messages(self, *args, **kwargs):
        return [r for r in super().search_messages(*args, **kwargs) if public_row_safe(r, self)]

    def search_conclusions(self, *args, **kwargs):
        return [r for r in super().search_conclusions(*args, **kwargs) if public_row_safe(r, self)]

    def search_turns(self, *args, **kwargs):
        return [r for r in super().search_turns(*args, **kwargs) if public_row_safe(r, self)]


def conservative_noise_regex():
    return re.compile(r"^\s*(?:reply exactly|health check(?: probe)?|test message|smoke[_ -]test)\s*[:=]\s*[\w.-]+\s*$", re.I)


def conservative_cleanup_reason(row, active_keys, seen_proposals, noise=None):
    key = legacy._memory_cleanup_key(row.get("content", ""))
    if key and key in active_keys:
        return "duplicates_active_memory"
    if key and key in seen_proposals:
        return "duplicate_open_proposal:" + seen_proposals[key]
    if conservative_noise_regex().fullmatch(row.get("content", "")):
        return "explicit_probe"
    return ""
