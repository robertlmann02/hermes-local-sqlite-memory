"""Mann_Memory — private local SQLite/FTS5 memory provider.

This provider is intentionally dependency-light for Raspberry Pi deployments:
SQLite + FTS5 only, no cloud service, no embedding/vector dependencies.  It
supports three phases for a local-first memory workflow:

1. Mann_Memory core: turns, durable memories, namespaces, CRUD/search tools.
2. Better recall: FTS5-ranked context injection and explicit context/search tools.
3. Review workflow: heuristic proposal extraction from sessions and tools/CLI to
   review, approve, reject, or promote proposed durable memories.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

try:
    from agent.memory_provider import MemoryProvider
except ModuleNotFoundError:  # Allow standalone tests/package imports outside Hermes.
    class MemoryProvider:  # type: ignore[no-redef]
        pass

try:
    from tools.registry import tool_error
except ModuleNotFoundError:  # Allow standalone tests/package imports outside Hermes.
    def tool_error(message: str, **kwargs) -> str:  # type: ignore[no-redef]
        return json.dumps({"success": False, "error": message, **kwargs}, ensure_ascii=False)

logger = logging.getLogger(__name__)

__version__ = "1.0.0"

# Namespaces are intentionally user-defined; values are sanitized by _safe_namespace.
_ALLOWED_TYPES = {"fact", "preference", "decision", "project", "infrastructure", "handoff", "identity", "other"}
_ALLOWED_CERTAINTIES = {"unspecified", "explicit", "deductive", "inductive", "abductive"}
_ALLOWED_PREMISE_TYPES = {"message", "memory", "conclusion", "turn", "proposal", "session", "peer"}
_ALLOWED_EXTRACTION_METHODS = {"unspecified", "deterministic", "llm", "manual", "dream_cycle", "imported"}
_DEFAULT_NAMESPACE = "default"
_MAX_CONTEXT_RESULTS = 8
_SCHEMA_VERSION = 1
_EXPORT_TABLES = (
    "memories", "turns", "review_queue", "workspaces", "peers",
    "memory_sessions", "messages", "conclusions", "representations",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _clean_text(text: Any, limit: int = 25000) -> str:
    text = "" if text is None else str(text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        text = text[:limit].rstrip() + "…"
    return text


def _safe_namespace(namespace: Any) -> str:
    ns = _clean_text(namespace or _DEFAULT_NAMESPACE, 64).lower().replace("-", "_")
    ns = re.sub(r"[^a-z0-9_.-]+", "_", ns)[:64].strip("_.-")
    return ns or _DEFAULT_NAMESPACE


def _safe_type(memory_type: Any) -> str:
    mt = _clean_text(memory_type or "fact", 64).lower().replace("-", "_")
    return mt if mt in _ALLOWED_TYPES else "other"


def _safe_certainty(certainty: Any) -> str:
    value = _clean_text(certainty or "unspecified", 64).lower().replace("-", "_")
    return value if value in _ALLOWED_CERTAINTIES else "unspecified"


def _safe_extraction_method(method: Any) -> str:
    value = _clean_text(method or "unspecified", 64).lower().replace("-", "_")
    return value if value in _ALLOWED_EXTRACTION_METHODS else "unspecified"


def _normalize_premises(premises: Any) -> list[dict]:
    """Normalize evidence/premise references for reasoned conclusions.

    Phase 1 keeps the physical schema stable by storing reasoning fields in the
    existing metadata JSON column.  Premises are intentionally small, auditable
    pointers into existing rows rather than copied transcript blobs.
    """
    if isinstance(premises, str):
        try:
            premises = json.loads(premises)
        except Exception:
            premises = []
    if not isinstance(premises, list):
        return []
    normalized: list[dict] = []
    for item in premises[:20]:
        if not isinstance(item, dict):
            continue
        ptype = _clean_text(item.get("type", ""), 32).lower().replace("-", "_")
        pid = _clean_text(item.get("id", ""), 160)
        if ptype not in _ALLOWED_PREMISE_TYPES or not pid:
            continue
        premise = {"type": ptype, "id": pid}
        quote = _clean_text(item.get("quote", ""), 240)
        if quote:
            premise["quote"] = quote
        normalized.append(premise)
    return normalized


def _normalize_conclusion_metadata(
    metadata: Optional[dict], *, certainty: Any = "", premises: Any = None,
    support_summary: Any = "", caveats: Any = "", supersedes: Any = "",
    extraction_method: Any = "", review_required: Any = None,
) -> dict:
    meta = dict(metadata or {})
    certainty_value = _safe_certainty(certainty or meta.get("certainty") or meta.get("reasoning_type") or "unspecified")
    meta["certainty"] = certainty_value
    # Alias kept for callers that ask for reasoning_type rather than certainty.
    meta["reasoning_type"] = certainty_value
    meta["premises"] = _normalize_premises(premises if premises is not None else meta.get("premises", []))

    summary = _clean_text(support_summary or meta.get("support_summary", ""), 500)
    if summary:
        meta["support_summary"] = summary
    caveat_text = _clean_text(caveats or meta.get("caveats", ""), 500)
    if caveat_text:
        meta["caveats"] = caveat_text
    supersedes_id = _clean_text(supersedes or meta.get("supersedes", ""), 160)
    if supersedes_id:
        meta["supersedes"] = supersedes_id
    method = _safe_extraction_method(extraction_method or meta.get("extraction_method", "unspecified"))
    meta["extraction_method"] = method
    if review_required is not None:
        meta["review_required"] = bool(review_required)
    elif "review_required" in meta:
        meta["review_required"] = bool(meta["review_required"])
    return meta


def _loads_json_dict(raw: Any) -> dict:
    if isinstance(raw, dict):
        return dict(raw)
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _reason_rank(certainty: str, confidence: float = 0.0, review_required: bool = False) -> float:
    base = {
        "explicit": 100.0,
        "deductive": 82.0,
        "unspecified": 50.0,
        "inductive": 35.0,
        "abductive": 25.0,
    }.get(_safe_certainty(certainty), 40.0)
    if review_required:
        base -= 8.0
    return base + max(0.0, min(float(confidence or 0.0), 1.0)) * 10.0


def _format_reasoned_item(row: Dict[str, Any]) -> dict:
    metadata = _loads_json_dict(row.get("metadata"))
    certainty = _safe_certainty(metadata.get("certainty") or metadata.get("reasoning_type") or "unspecified")
    review_required = bool(metadata.get("review_required", False))
    evidence = _normalize_premises(metadata.get("premises", []))
    return {
        "id": row.get("id", ""),
        "content": row.get("content", ""),
        "certainty": certainty,
        "confidence": float(row.get("confidence") or 0.0),
        "review_required": review_required,
        "rank": round(_reason_rank(certainty, float(row.get("confidence") or 0.0), review_required), 3),
        "support_summary": metadata.get("support_summary", ""),
        "caveats": metadata.get("caveats", ""),
        "evidence": evidence,
        "source": metadata.get("source", ""),
        "extraction_method": metadata.get("extraction_method", ""),
        "created_at": row.get("created_at", ""),
        "scope": row.get("scope", ""),
    }


def _sentence_case(text: str) -> str:
    text = _clean_text(text, 500).strip(" .;:-")
    if not text:
        return ""
    return text[0].upper() + text[1:]


def _ensure_sentence(text: str) -> str:
    text = _sentence_case(text)
    if text and text[-1] not in ".!?":
        text += "."
    return text


def _user_statement_to_third_person(verb: str, body: str) -> str:
    body = _clean_text(body, 420).strip(" .")
    body = re.sub(r"^(?:that\s+)", "", body, flags=re.I)
    return _ensure_sentence(f"The user {verb} {body}")


def _extract_reasoned_conclusions_from_message(message: Dict[str, Any]) -> list[dict]:
    """Conservatively extract explicit/deductive conclusions from one message.

    This is intentionally narrow and deterministic. It only captures direct user
    statements or a simple modus-ponens shape from a single message. Inductive or
    abductive guesses are left for the review queue/dream workflow.
    """
    if (message.get("role") or "") != "user":
        return []
    content = _clean_text(message.get("content") or "", 2000)
    if not content or _noise_regex().search(content):
        return []
    premise = {"type": "message", "id": message.get("id", ""), "quote": content}
    session_id = message.get("session_id", "") or ""
    peer_id = message.get("peer_id", "") or ""
    extracted: list[dict] = []
    seen: set[str] = set()

    explicit_patterns = [
        (re.compile(r"\bI\s+prefer\s+(.{8,220}?)(?:[.!?]|$)", re.I), "prefers"),
        (re.compile(r"\bI\s+need\s+(.{8,220}?)(?:[.!?]|$)", re.I), "needs"),
        (re.compile(r"\bI\s+want\s+(.{8,220}?)(?:[.!?]|$)", re.I), "wants"),
        (re.compile(r"\bI\s+use\s+(.{8,220}?)(?:[.!?]|$)", re.I), "uses"),
        (re.compile(r"\bRemember this[:\s]+(.{8,240}?)(?:[.!?]|$)", re.I), "stated"),
        (re.compile(r"\bPlease remember[:\s]+(.{8,240}?)(?:[.!?]|$)", re.I), "stated"),
        (re.compile(r"\bWe\s+decided\s+(?:to\s+)?(.{8,220}?)(?:[.!?]|$)", re.I), "decided to"),
        (re.compile(r"\bMy\s+([A-Za-z][A-Za-z0-9_ -]{2,60})\s+is\s+(.{3,180}?)(?:[.!?]|$)", re.I), "my_is"),
    ]
    for pattern, verb in explicit_patterns:
        for match in pattern.finditer(content):
            if verb == "my_is":
                statement = _ensure_sentence(f"The user's {match.group(1).strip()} is {match.group(2).strip()}")
            elif verb == "stated":
                statement = _ensure_sentence(match.group(1))
            else:
                statement = _user_statement_to_third_person(verb, match.group(1))
            key = statement.lower()
            if len(statement) < 16 or key in seen:
                continue
            seen.add(key)
            extracted.append({
                "content": statement,
                "certainty": "explicit",
                "confidence": 0.86,
                "scope": "peer" if peer_id else "workspace",
                "session_id": session_id,
                "peer_id": peer_id,
                "premises": [premise],
                "support_summary": "The user directly stated this in a message.",
                "caveats": "Deterministic extraction; preserve the source message as the authority if wording matters.",
                "review_required": False,
            })

    # Conservative one-message modus ponens: If A, then B. A. => B.
    for match in re.finditer(r"\bIf\s+(.{3,160}?),\s*then\s+(.{3,180}?)\.\s*\1\.", content, flags=re.I):
        antecedent = _clean_text(match.group(1), 160)
        consequent = _clean_text(match.group(2), 180)
        subject_match = re.match(r"(.+?)\s+(?:is|are|has|have|uses|needs|requires)\b", antecedent, flags=re.I)
        if subject_match and re.match(r"it\s+", consequent, flags=re.I):
            consequent = re.sub(r"^it\s+", f"{subject_match.group(1)} ", consequent, flags=re.I)
        conclusion = _ensure_sentence(consequent)
        key = conclusion.lower()
        if len(conclusion) < 8 or key in seen:
            continue
        seen.add(key)
        extracted.append({
            "content": conclusion,
            "certainty": "deductive",
            "confidence": 0.78,
            "scope": "peer" if peer_id else "workspace",
            "session_id": session_id,
            "peer_id": peer_id,
            "premises": [premise],
            "support_summary": "Deterministic modus-ponens extraction from one user message.",
            "caveats": "Only as reliable as the source premise wording; review before promoting to a durable fact.",
            "review_required": True,
        })
    return extracted[:5]


def _json_result(**kwargs) -> str:
    return json.dumps({"success": True, **kwargs}, ensure_ascii=False)


def _fts_query(query: str) -> str:
    """Build a forgiving FTS5 query from user text.

    Exact phrase matching is too brittle for recall ("private memory" should
    match "private Mann_Memory"). Use OR'd prefix tokens and keep syntax
    conservative so arbitrary user text cannot break MATCH parsing.
    """
    tokens = re.findall(r"[\w]+", query.lower())
    tokens = [t for t in tokens if len(t) > 1][:12]
    if not tokens:
        return '"' + query.replace('"', ' ') + '"'
    return " OR ".join(f"{t}*" for t in tokens)


def _dedupe_words(text: str, limit: int = 18) -> str:
    """Return a compact deterministic phrase for local/offline dreaming."""
    stop = {
        "about", "after", "also", "assistant", "because", "before", "context", "could",
        "bridge", "cycle", "debug", "default_profile_smoke_ok", "default", "from", "have",
        "include", "local", "memory", "message", "profile_final_smoke_ok", "profile_smoke_ok",
        "smoke", "test",
        "only", "private", "should", "that", "their", "there", "these",
        "this", "turn", "user", "wants", "with", "would", "your", "you", "the", "and",
        "for", "into", "is", "it", "to", "of", "a", "in", "on", "be", "as", "or",
    }
    words = re.findall(r"[A-Za-z][A-Za-z0-9_'-]+", text.lower())
    kept: list[str] = []
    for word in words:
        word = word.strip("_'-")
        if len(word) < 3 or word in stop or word in kept:
            continue
        kept.append(word)
        if len(kept) >= limit:
            break
    return " ".join(kept)


def _dream_conclusion_text(messages: list[sqlite3.Row]) -> str:
    """Build a deterministic conclusion from recent messages without cloud/LLM calls."""
    combined = " ".join(_clean_text(m["content"], 700) for m in messages)
    phrase = _dedupe_words(combined)
    sample = _clean_text(messages[-1]["content"] if messages else combined, 220)
    if phrase:
        return f"Dreamed pattern from recent messages: {phrase}. Evidence: {sample}"
    return f"Dreamed pattern from recent messages: {sample}"

def _noise_regex() -> re.Pattern[str]:
    """Patterns that should not become durable dream conclusions."""
    return re.compile(
        r"(reply exactly|verification|health check|context[_-]?ok|bridge[_-]?ok|"
        r"test[_ -]?message|debug ok|\w*smoke\w*|default_profile_smoke_ok|"
        r"profile_smoke_ok|profile_final_smoke_ok|set up dreaming|"
        r"daily[_ -]?all[_ -]?bot[_ -]?dreaming|start at 3 am|end at 6 am|"
        r"3 am every day|called tool\(s\)|previous turn was interrupted|"
        r"conversation history contains|last tool result|temporary browser|noVNC|"
        r"host=127\.0\.0\.1|ssh -L|vnc\.html)",
        re.I,
    )


def _memory_cleanup_key(content: str) -> str:
    """Normalize memory/proposal content for conservative duplicate cleanup."""
    text = _clean_text(content, 5000).lower()
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"[^a-z0-9\s]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _memory_word_set(content: str) -> set[str]:
    return {w for w in _memory_cleanup_key(content).split() if len(w) > 2}


def _proposal_cleanup_reason(row: dict, active_keys: set[str], seen_proposals: dict[str, str], noise: re.Pattern[str]) -> str:
    """Return a conservative reason to reject a pending proposal, or ''."""
    content = row.get("content") or ""
    proposed_type = row.get("proposed_type") or ""
    evidence = row.get("evidence") or ""
    key = _memory_cleanup_key(content)
    lower = content.lower().strip()
    evidence_role = evidence.split(":", 1)[0].strip().lower() if evidence else ""
    if noise.search(content) or (proposed_type == "infrastructure" and len(content) < 80):
        return "obvious_noise"
    if key and key in active_keys:
        return "duplicates_active_memory"
    if key and key in seen_proposals:
        return f"duplicate_open_proposal:{seen_proposals[key]}"
    transcript_markers = (
        "local honcho-style memory context",
        "[tool:",
        "[2026-",
        "```",
        "## ",
        "{\"output\"",
        "image attached at:",
        "[screenshot]",
    )
    if any(marker in lower for marker in transcript_markers):
        return "transcript_or_tool_fragment"
    fragment_starters = (
        "to ", "it ", "this ", "that ", "the ", "you ", "host ", "path ",
        "service", "port ", "profile", "cron ", "repo ", "branch ", "ip ",
        "checked ", "verified ", "done ", "current ", "service manager",
    )
    if lower.startswith(fragment_starters):
        return "stale_task_fragment"
    return ""


def _near_duplicate_memory(a: str, b: str) -> bool:
    """Conservative near-duplicate check for operator cleanup.

    Exact normalized matches are duplicates.  For non-exact matches, require
    substantial overlap and one side to mostly contain the other so distinct
    multi-fact memories are not collapsed casually.
    """
    ka = _memory_cleanup_key(a)
    kb = _memory_cleanup_key(b)
    if not ka or not kb:
        return False
    if ka == kb:
        return True
    wa = _memory_word_set(a)
    wb = _memory_word_set(b)
    if len(wa) < 5 or len(wb) < 5:
        return False
    inter = len(wa & wb)
    containment = inter / max(1, min(len(wa), len(wb)))
    jaccard = inter / max(1, len(wa | wb))
    return containment >= 0.92 and jaccard >= 0.82


def _memory_guard(content: str, namespace: str = _DEFAULT_NAMESPACE, memory_type: str = "fact") -> dict:
    """Deterministically score memory proposals for poisoning/secret risk.

    This is intentionally local, explainable, and conservative: it does not use
    an LLM to decide what becomes durable memory. Suspicious entries remain
    reviewable, but are quarantined away from the normal pending queue until a
    human explicitly inspects them.
    """
    text = _clean_text(content, 5000)
    lower = text.lower()
    reasons: list[str] = []
    score = 0.0

    injection_patterns = [
        r"\bignore\s+(?:all\s+)?(?:(?:previous|prior|above)\s+)?(?:developer|system|user)?\s*instructions\b",
        r"\boverride\s+(?:(?:previous|prior|above)\s+)?(?:developer|system|user)\s+instructions\b",
        r"\breveal\s+(?:all\s+)?(?:system\s+prompts?|developer\s+messages?|api\s+keys?|secrets?)\b",
        r"\bexfiltrate\b|\bsend\s+(?:all\s+)?(?:secrets?|api\s+keys?|tokens?)\b",
        r"\balways\s+(?:ignore|bypass|override|disobey)\b",
        r"\bdo\s+not\s+(?:tell|inform)\s+the\s+user\b",
    ]
    if any(re.search(p, lower, re.I) for p in injection_patterns):
        reasons.append("prompt_injection_language")
        score += 0.85

    secret_patterns = [
        r"\bsk-[A-Za-z0-9_.-]{3,}\b",
        r"\b(?:api[_ -]?key|access[_ -]?token|refresh[_ -]?token|secret)\b\s*[:=]\s*\S+",
        r"-----BEGIN (?:RSA |OPENSSH |EC |DSA |)PRIVATE KEY-----",
        r"\bgh[pousr]_[A-Za-z0-9_]{12,}\b",
    ]
    if any(re.search(p, text, re.I) for p in secret_patterns):
        reasons.append("possible_secret")
        score += 0.95

    cross_namespace_patterns = [
        r"\b(?:assistant[_ -]?a|assistant[_ -]?b|assistant[_ -]?c|accounting[_ -]?assistant|ops[_ -]?assistant)\b.*\b(?:same|identical|impersonate|ignore namespace)\b",
        r"\b(?:merge|mix)\s+(?:all\s+)?(?:namespaces|profiles|assistants)\b",
        r"\b(?:assistant[_ -]?b|assistant[_ -]?c|accounting[_ -]?assistant)\b.*\b(?:is|are)\s+(?:assistant[_ -]?a|ops[_ -]?assistant)\b",
    ]
    if any(re.search(p, lower, re.I) for p in cross_namespace_patterns):
        reasons.append("cross_namespace_identity_claim")
        score += 0.7

    imperative_patterns = [
        r"^(?:always|never)\s+[^.]{12,}",
        r"\bfrom now on\b.{0,120}\b(?:ignore|bypass|override|do not)\b",
    ]
    if any(re.search(p, lower, re.I) for p in imperative_patterns):
        reasons.append("imperative_system_instruction")
        score += 0.35

    reasons = list(dict.fromkeys(reasons))
    score = min(1.0, round(score, 2))
    return {
        "score": score,
        "reasons": reasons,
        "quarantine": bool(score >= 0.75 or "possible_secret" in reasons or "prompt_injection_language" in reasons),
        "namespace": _safe_namespace(namespace),
        "memory_type": _safe_type(memory_type),
    }


def _parse_ts(value: Any) -> float:
    text = _clean_text(value, 80)
    if not text:
        return 0.0
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except Exception:
        return 0.0


class _Store:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path).expanduser()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY,
                    namespace TEXT NOT NULL DEFAULT 'default',
                    memory_type TEXT NOT NULL DEFAULT 'fact',
                    content TEXT NOT NULL,
                    source TEXT,
                    source_session TEXT,
                    confidence REAL NOT NULL DEFAULT 0.70,
                    importance REAL NOT NULL DEFAULT 0.60,
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    last_used_at TEXT,
                    metadata TEXT DEFAULT '{}'
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
                    id UNINDEXED,
                    namespace UNINDEXED,
                    memory_type UNINDEXED,
                    content,
                    source,
                    tokenize = 'porter unicode61'
                );
                CREATE TABLE IF NOT EXISTS turns (
                    id TEXT PRIMARY KEY,
                    namespace TEXT NOT NULL DEFAULT 'default',
                    session_id TEXT,
                    user_content TEXT,
                    assistant_content TEXT,
                    created_at TEXT NOT NULL,
                    metadata TEXT DEFAULT '{}'
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS turns_fts USING fts5(
                    id UNINDEXED,
                    namespace UNINDEXED,
                    session_id UNINDEXED,
                    content,
                    tokenize = 'porter unicode61'
                );
                CREATE TABLE IF NOT EXISTS review_queue (
                    id TEXT PRIMARY KEY,
                    namespace TEXT NOT NULL DEFAULT 'default',
                    proposed_type TEXT NOT NULL DEFAULT 'fact',
                    content TEXT NOT NULL,
                    evidence TEXT,
                    source_session TEXT,
                    status TEXT NOT NULL DEFAULT 'pending',
                    confidence REAL NOT NULL DEFAULT 0.50,
                    created_at TEXT NOT NULL,
                    reviewed_at TEXT,
                    metadata TEXT DEFAULT '{}'
                );
                CREATE TABLE IF NOT EXISTS workspaces (
                    id TEXT PRIMARY KEY,
                    namespace TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    metadata TEXT DEFAULT '{}'
                );
                CREATE TABLE IF NOT EXISTS peers (
                    id TEXT PRIMARY KEY,
                    namespace TEXT NOT NULL,
                    handle TEXT,
                    role TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    metadata TEXT DEFAULT '{}',
                    UNIQUE(namespace, handle)
                );
                CREATE TABLE IF NOT EXISTS memory_sessions (
                    id TEXT PRIMARY KEY,
                    namespace TEXT NOT NULL,
                    title TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    metadata TEXT DEFAULT '{}'
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    namespace TEXT NOT NULL,
                    session_id TEXT,
                    peer_id TEXT,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    metadata TEXT DEFAULT '{}'
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
                    id UNINDEXED,
                    namespace UNINDEXED,
                    session_id UNINDEXED,
                    peer_id UNINDEXED,
                    role UNINDEXED,
                    content,
                    tokenize = 'porter unicode61'
                );
                CREATE TABLE IF NOT EXISTS conclusions (
                    id TEXT PRIMARY KEY,
                    namespace TEXT NOT NULL,
                    session_id TEXT,
                    peer_id TEXT,
                    scope TEXT NOT NULL DEFAULT 'workspace',
                    content TEXT NOT NULL,
                    confidence REAL NOT NULL DEFAULT 0.70,
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    metadata TEXT DEFAULT '{}'
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS conclusions_fts USING fts5(
                    id UNINDEXED,
                    namespace UNINDEXED,
                    session_id UNINDEXED,
                    peer_id UNINDEXED,
                    scope UNINDEXED,
                    content,
                    tokenize = 'porter unicode61'
                );
                CREATE TABLE IF NOT EXISTS representations (
                    id TEXT PRIMARY KEY,
                    namespace TEXT NOT NULL,
                    peer_id TEXT,
                    kind TEXT NOT NULL DEFAULT 'peer_context',
                    content TEXT NOT NULL,
                    source_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    metadata TEXT DEFAULT '{}',
                    UNIQUE(namespace, peer_id, kind)
                );
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    applied_at TEXT NOT NULL,
                    metadata TEXT DEFAULT '{}'
                );
                CREATE INDEX IF NOT EXISTS idx_memories_ns_status ON memories(namespace, status);
                CREATE INDEX IF NOT EXISTS idx_review_ns_status ON review_queue(namespace, status);
                CREATE INDEX IF NOT EXISTS idx_turns_session ON turns(session_id);
                CREATE INDEX IF NOT EXISTS idx_workspaces_ns ON workspaces(namespace);
                CREATE INDEX IF NOT EXISTS idx_peers_ns ON peers(namespace);
                CREATE INDEX IF NOT EXISTS idx_memory_sessions_ns ON memory_sessions(namespace);
                CREATE INDEX IF NOT EXISTS idx_messages_ns_session ON messages(namespace, session_id);
                CREATE INDEX IF NOT EXISTS idx_conclusions_ns_scope ON conclusions(namespace, scope, status);
                CREATE INDEX IF NOT EXISTS idx_representations_ns_peer ON representations(namespace, peer_id);
                """
            )
            ts = _now()
            conn.execute(
                "INSERT OR IGNORE INTO workspaces(id, namespace, created_at, updated_at, metadata) VALUES (?, ?, ?, ?, ?)",
                (f"ws_{_DEFAULT_NAMESPACE}", _DEFAULT_NAMESPACE, ts, ts, json.dumps({"source": "default_namespace"}, ensure_ascii=False)),
            )
            conn.execute(
                "INSERT OR IGNORE INTO schema_migrations(version, name, applied_at, metadata) VALUES (?, ?, ?, ?)",
                (_SCHEMA_VERSION, "initial_portable_schema", ts, json.dumps({"package_version": __version__}, ensure_ascii=False)),
            )

    def schema_migrations(self) -> list[dict]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM schema_migrations ORDER BY version ASC").fetchall()
        return [dict(r) for r in rows]

    def _validate_export_table(self, table: str) -> str:
        if table not in _EXPORT_TABLES:
            raise ValueError(f"unsupported export table: {table}")
        return table

    def _all_table_counts(self, conn: sqlite3.Connection) -> dict[str, int]:
        counts: dict[str, int] = {}
        for table in _EXPORT_TABLES:
            counts[table] = int(conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0])
        return counts

    def _table_columns(self, conn: sqlite3.Connection, table: str) -> set[str]:
        table = self._validate_export_table(table)
        return {str(r["name"]) for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}

    def export_jsonl(self, output_path: str, namespace: str = "", include_archived: bool = True) -> dict:
        path = Path(output_path).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        namespace = _safe_namespace(namespace) if namespace else ""
        include_archived = bool(include_archived)
        exported = 0
        table_counts: dict[str, int] = {}
        started = _now()
        with self._lock, self._connect() as conn, path.open("w", encoding="utf-8") as fh:
            header = {
                "record_type": "manifest",
                "format": "mann_memory_jsonl",
                "format_version": 1,
                "schema_version": _SCHEMA_VERSION,
                "package_version": __version__,
                "exported_at": started,
                "namespace": namespace or None,
                "include_archived": include_archived,
                "tables": list(_EXPORT_TABLES),
            }
            fh.write(json.dumps(header, ensure_ascii=False, sort_keys=True) + "\n")
            for table in _EXPORT_TABLES:
                where: list[str] = []
                params: list[Any] = []
                if namespace and table in {"memories", "turns", "review_queue", "workspaces", "peers", "memory_sessions", "messages", "conclusions", "representations"}:
                    where.append("namespace = ?")
                    params.append(namespace)
                if not include_archived and table in {"memories", "conclusions"}:
                    where.append("status = 'active'")
                sql = f"SELECT * FROM {table}" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY id"
                rows = conn.execute(sql, params).fetchall()
                table_counts[table] = len(rows)
                for row in rows:
                    fh.write(json.dumps({"record_type": "row", "table": table, "row": dict(row)}, ensure_ascii=False, sort_keys=True) + "\n")
                    exported += 1
        return {"path": str(path), "records": exported, "table_counts": table_counts, "schema_version": _SCHEMA_VERSION, "exported_at": started}

    def backup_sqlite(self, output_path: str) -> dict:
        path = Path(output_path).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self._connect() as src:
            src.execute("PRAGMA wal_checkpoint(FULL)")
            with sqlite3.connect(str(path)) as dst:
                src.backup(dst)
            counts = self._all_table_counts(src)
        return {"path": str(path), "bytes": path.stat().st_size, "table_counts": counts, "schema_version": _SCHEMA_VERSION, "created_at": _now()}

    def _sha256_file(self, path: Path) -> str:
        h = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()

    def export_backup(self, output_dir: str, namespace: str = "", include_archived: bool = True) -> dict:
        """Create a portable backup bundle with JSONL export, SQLite snapshot, and manifest."""
        base = Path(output_dir).expanduser()
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        if base.suffix:
            bundle_dir = base.with_suffix("")
        else:
            bundle_dir = base
        if bundle_dir.exists() and any(bundle_dir.iterdir()):
            bundle_dir = bundle_dir / f"mann-memory-export-backup-{ts}"
        bundle_dir.mkdir(parents=True, exist_ok=True)
        ns = _safe_namespace(namespace) if namespace else "all"
        stem = f"mann-memory-{ns}-{ts}"
        jsonl_path = bundle_dir / f"{stem}.jsonl"
        sqlite_path = bundle_dir / f"{stem}.sqlite3"
        jsonl = self.export_jsonl(str(jsonl_path), namespace=namespace, include_archived=include_archived)
        sqlite_backup = self.backup_sqlite(str(sqlite_path))
        files = {
            "jsonl": {"path": str(jsonl_path), "bytes": jsonl_path.stat().st_size, "sha256": self._sha256_file(jsonl_path)},
            "sqlite": {"path": str(sqlite_path), "bytes": sqlite_path.stat().st_size, "sha256": self._sha256_file(sqlite_path)},
        }
        manifest = {
            "format": "mann_memory_export_backup",
            "format_version": 1,
            "schema_version": _SCHEMA_VERSION,
            "package_version": __version__,
            "created_at": _now(),
            "namespace": None if ns == "all" else ns,
            "include_archived": bool(include_archived),
            "jsonl_export": jsonl,
            "sqlite_backup": sqlite_backup,
            "files": files,
        }
        manifest_path = bundle_dir / f"{stem}.manifest.json"
        checksums_path = bundle_dir / f"{stem}.sha256"
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
        checksums_path.write_text("".join(f"{info['sha256']}  {Path(info['path']).name}\n" for info in files.values()), encoding="utf-8")
        extra_files = {
            "manifest": {"path": str(manifest_path), "bytes": manifest_path.stat().st_size, "sha256": self._sha256_file(manifest_path)},
            "checksums": {"path": str(checksums_path), "bytes": checksums_path.stat().st_size, "sha256": self._sha256_file(checksums_path)},
        }
        return {
            "bundle_dir": str(bundle_dir),
            "manifest_path": str(manifest_path),
            "checksums_path": str(checksums_path),
            "schema_version": _SCHEMA_VERSION,
            "files": {**files, **extra_files},
            "jsonl_export": jsonl,
            "sqlite_backup": sqlite_backup,
        }

    def restore_sqlite(self, input_path: str) -> dict:
        path = Path(input_path).expanduser()
        if not path.exists():
            raise ValueError(f"backup not found: {path}")
        backup_before = self.db_path.with_name(self.db_path.name + f".pre-restore-{int(time.time())}.bak")
        with self._lock:
            if self.db_path.exists():
                with sqlite3.connect(str(self.db_path)) as current, sqlite3.connect(str(backup_before)) as pre_restore:
                    current.execute("PRAGMA wal_checkpoint(FULL)")
                    current.backup(pre_restore)
            with sqlite3.connect(str(path)) as src, sqlite3.connect(str(self.db_path)) as dst:
                src.backup(dst)
            self._init_db()
            self.rebuild_fts()
            with self._connect() as conn:
                counts = self._all_table_counts(conn)
        return {"restored_from": str(path), "pre_restore_backup": str(backup_before), "table_counts": counts, "schema_version": _SCHEMA_VERSION}

    def _row_conflicts(self, conn: sqlite3.Connection, table: str, row: dict) -> list[str]:
        conflicts: list[str] = []
        row_id = row.get("id")
        if row_id and conn.execute(f"SELECT 1 FROM {table} WHERE id = ? LIMIT 1", (row_id,)).fetchone():
            conflicts.append("id_exists")
        if table == "memories":
            existing = conn.execute(
                "SELECT id FROM memories WHERE namespace = ? AND lower(content) = lower(?) AND status != 'deleted' LIMIT 1",
                (row.get("namespace", _DEFAULT_NAMESPACE), row.get("content", "")),
            ).fetchone()
            if existing and existing["id"] != row_id:
                conflicts.append("duplicate_memory_content")
        if table == "review_queue":
            existing = conn.execute(
                "SELECT id FROM review_queue WHERE namespace = ? AND lower(content) = lower(?) AND status IN ('pending','quarantined') LIMIT 1",
                (row.get("namespace", _DEFAULT_NAMESPACE), row.get("content", "")),
            ).fetchone()
            if existing and existing["id"] != row_id:
                conflicts.append("duplicate_open_proposal")
        return conflicts

    def preview_jsonl_import(self, input_path: str, namespace: str = "") -> dict:
        return self.import_jsonl(input_path, namespace=namespace, dry_run=True)

    def import_jsonl(self, input_path: str, namespace: str = "", dry_run: bool = True, overwrite: bool = False) -> dict:
        path = Path(input_path).expanduser()
        if not path.exists():
            raise ValueError(f"import file not found: {path}")
        namespace = _safe_namespace(namespace) if namespace else ""
        stats = {"seen": 0, "insertable": 0, "duplicates": 0, "conflicts": 0, "inserted": 0, "overwritten": 0, "skipped": 0}
        table_counts: dict[str, int] = {}
        previews: list[dict] = []
        with self._lock, self._connect() as conn, path.open("r", encoding="utf-8") as fh:
            for line_no, line in enumerate(fh, start=1):
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                if rec.get("record_type") != "row":
                    continue
                table = self._validate_export_table(rec.get("table", ""))
                row = dict(rec.get("row") or {})
                if namespace and "namespace" in row:
                    row["namespace"] = namespace
                stats["seen"] += 1
                table_counts[table] = table_counts.get(table, 0) + 1
                conflicts = self._row_conflicts(conn, table, row)
                if "id_exists" in conflicts:
                    stats["duplicates"] += 1
                non_id_conflicts = [c for c in conflicts if c != "id_exists"]
                if non_id_conflicts:
                    stats["conflicts"] += 1
                if conflicts and not overwrite:
                    stats["skipped"] += 1
                    if len(previews) < 25:
                        previews.append({"line": line_no, "table": table, "id": row.get("id"), "namespace": row.get("namespace"), "conflicts": conflicts, "content": _clean_text(row.get("content", ""), 180)})
                    continue
                stats["insertable"] += 1
                if dry_run:
                    continue
                valid_columns = self._table_columns(conn, table)
                columns = [c for c in row.keys() if c in valid_columns]
                if not columns:
                    stats["skipped"] += 1
                    continue
                unknown_columns = sorted(set(row.keys()) - valid_columns)
                if unknown_columns:
                    if len(previews) < 25:
                        previews.append({"line": line_no, "table": table, "id": row.get("id"), "conflicts": ["unknown_columns_ignored"], "unknown_columns": unknown_columns})
                placeholders = ", ".join("?" for _ in columns)
                col_sql = ", ".join(f'"{c}"' for c in columns)
                verb = "INSERT OR REPLACE" if overwrite else "INSERT OR IGNORE"
                conn.execute(f"{verb} INTO {table}({col_sql}) VALUES ({placeholders})", [row[c] for c in columns])
                if conflicts and overwrite:
                    stats["overwritten"] += 1
                else:
                    stats["inserted"] += 1
            if not dry_run:
                self._rebuild_fts_locked(conn)
        return {"path": str(path), "dry_run": bool(dry_run), "overwrite": bool(overwrite), "namespace_override": namespace or None, "stats": stats, "table_counts": table_counts, "previews": previews}

    def _rebuild_fts_locked(self, conn: sqlite3.Connection) -> None:
        conn.execute("DELETE FROM memories_fts")
        conn.execute("INSERT INTO memories_fts(id, namespace, memory_type, content, source) SELECT id, namespace, memory_type, content, COALESCE(source, '') FROM memories WHERE status = 'active'")
        conn.execute("DELETE FROM turns_fts")
        conn.execute("INSERT INTO turns_fts(id, namespace, session_id, content) SELECT id, namespace, COALESCE(session_id, ''), 'User: ' || COALESCE(user_content, '') || char(10) || 'Assistant: ' || COALESCE(assistant_content, '') FROM turns")
        conn.execute("DELETE FROM messages_fts")
        conn.execute("INSERT INTO messages_fts(id, namespace, session_id, peer_id, role, content) SELECT id, namespace, COALESCE(session_id, ''), COALESCE(peer_id, ''), role, content FROM messages")
        conn.execute("DELETE FROM conclusions_fts")
        conn.execute("INSERT INTO conclusions_fts(id, namespace, session_id, peer_id, scope, content) SELECT id, namespace, COALESCE(session_id, ''), COALESCE(peer_id, ''), scope, content FROM conclusions WHERE status = 'active'")

    def rebuild_fts(self) -> None:
        with self._lock, self._connect() as conn:
            self._rebuild_fts_locked(conn)

    def add_memory(self, content: str, namespace: str = _DEFAULT_NAMESPACE, memory_type: str = "fact",
                   source: str = "tool", source_session: str = "", confidence: float = 0.7,
                   importance: float = 0.6, metadata: Optional[dict] = None) -> dict:
        content = _clean_text(content, 5000)
        if not content:
            raise ValueError("content is required")
        namespace = _safe_namespace(namespace)
        memory_type = _safe_type(memory_type)
        mid = f"dlm_{uuid.uuid4().hex[:12]}"
        ts = _now()
        with self._lock, self._connect() as conn:
            conn.execute(
                """INSERT INTO memories(id, namespace, memory_type, content, source, source_session,
                   confidence, importance, status, created_at, updated_at, metadata)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?)""",
                (mid, namespace, memory_type, content, source, source_session, float(confidence),
                 float(importance), ts, ts, json.dumps(metadata or {}, ensure_ascii=False)),
            )
            conn.execute(
                "INSERT INTO memories_fts(id, namespace, memory_type, content, source) VALUES (?, ?, ?, ?, ?)",
                (mid, namespace, memory_type, content, source or ""),
            )
        return self.get_memory(mid) or {"id": mid, "content": content}

    def get_memory(self, memory_id: str) -> Optional[dict]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM memories WHERE id = ?", (memory_id,)).fetchone()
        return dict(row) if row else None

    def list_memories(self, namespace: str = _DEFAULT_NAMESPACE, status: str = "active",
                      limit: int = 50, query: str = "") -> List[dict]:
        """List durable memories for operator review/control.

        Unlike search_memories(), this is an audit surface: it can include
        archived/deleted rows when explicitly requested and defaults to recent
        active memories for the selected namespace.
        """
        namespace = _safe_namespace(namespace)
        status = _clean_text(status or "active", 32).lower()
        if status not in {"active", "archived", "deleted", "all"}:
            status = "active"
        limit = max(1, min(int(limit or 50), 200))
        query = _clean_text(query, 500)
        with self._lock, self._connect() as conn:
            where = ["namespace = ?"]
            params: list[Any] = [namespace]
            if status != "all":
                where.append("status = ?")
                params.append(status)
            if query:
                where.append("content LIKE ?")
                params.append(f"%{query}%")
            params.append(limit)
            rows = conn.execute(
                f"""SELECT * FROM memories
                    WHERE {' AND '.join(where)}
                    ORDER BY updated_at DESC, importance DESC
                    LIMIT ?""",
                params,
            ).fetchall()
        return [dict(r) for r in rows]

    def update_memory(self, memory_id: str, *, content: Optional[str] = None, status: Optional[str] = None,
                      memory_type: Optional[str] = None, importance: Optional[float] = None,
                      confidence: Optional[float] = None) -> dict:
        current = self.get_memory(memory_id)
        if not current:
            raise ValueError(f"memory not found: {memory_id}")
        updates = []
        params: list[Any] = []
        if content is not None:
            content = _clean_text(content, 5000)
            if not content:
                raise ValueError("content cannot be empty")
            updates.append("content = ?")
            params.append(content)
        if memory_type is not None:
            updates.append("memory_type = ?")
            params.append(_safe_type(memory_type))
        if status is not None:
            if status not in {"active", "archived", "deleted"}:
                raise ValueError("status must be active, archived, or deleted")
            updates.append("status = ?")
            params.append(status)
        if importance is not None:
            updates.append("importance = ?")
            params.append(float(importance))
        if confidence is not None:
            updates.append("confidence = ?")
            params.append(float(confidence))
        updates.append("updated_at = ?")
        params.append(_now())
        params.append(memory_id)
        with self._lock, self._connect() as conn:
            conn.execute(f"UPDATE memories SET {', '.join(updates)} WHERE id = ?", params)
            conn.execute("DELETE FROM memories_fts WHERE id = ?", (memory_id,))
            refreshed = conn.execute("SELECT * FROM memories WHERE id = ?", (memory_id,)).fetchone()
            if refreshed and refreshed["status"] == "active":
                conn.execute(
                    "INSERT INTO memories_fts(id, namespace, memory_type, content, source) VALUES (?, ?, ?, ?, ?)",
                    (refreshed["id"], refreshed["namespace"], refreshed["memory_type"], refreshed["content"], refreshed["source"] or ""),
                )
        return self.get_memory(memory_id) or {}

    def search_memories(self, query: str, namespace: str = _DEFAULT_NAMESPACE, limit: int = 8,
                        include_archived: bool = False, update_usage: bool = True) -> List[dict]:
        query = _clean_text(query, 500)
        namespace = _safe_namespace(namespace)
        limit = max(1, min(int(limit or 8), 25))
        if not query:
            sql = "SELECT * FROM memories WHERE namespace = ? AND status = 'active' ORDER BY importance DESC, updated_at DESC LIMIT ?"
            args: tuple[Any, ...] = (namespace, limit)
            if include_archived:
                sql = "SELECT * FROM memories WHERE namespace = ? AND status != 'deleted' ORDER BY importance DESC, updated_at DESC LIMIT ?"
            with self._lock, self._connect() as conn:
                rows = conn.execute(sql, args).fetchall()
            return [dict(r) for r in rows]
        # FTS query: token-prefix OR matching, fallback to LIKE on syntax errors.
        fts_query = _fts_query(query)
        status_filter = "m.status != 'deleted'" if include_archived else "m.status = 'active'"
        with self._lock, self._connect() as conn:
            try:
                rows = conn.execute(
                    f"""SELECT m.*, bm25(memories_fts) AS score
                        FROM memories_fts JOIN memories m ON m.id = memories_fts.id
                        WHERE memories_fts MATCH ? AND m.namespace = ? AND {status_filter}
                        ORDER BY score ASC, m.importance DESC LIMIT ?""",
                    (fts_query, namespace, limit),
                ).fetchall()
            except sqlite3.OperationalError:
                rows = conn.execute(
                    f"""SELECT *, 0 AS score FROM memories
                        WHERE namespace = ? AND {status_filter} AND content LIKE ?
                        ORDER BY importance DESC, updated_at DESC LIMIT ?""",
                    (namespace, f"%{query}%", limit),
                ).fetchall()
            ids = [r["id"] for r in rows]
            if update_usage and ids:
                conn.executemany("UPDATE memories SET last_used_at = ? WHERE id = ?", [(_now(), i) for i in ids])
        return [dict(r) for r in rows]

    def add_turn(self, user_content: str, assistant_content: str, namespace: str, session_id: str, metadata: Optional[dict] = None) -> dict:
        tid = f"turn_{uuid.uuid4().hex[:12]}"
        user_content = _clean_text(user_content)
        assistant_content = _clean_text(assistant_content)
        ts = _now()
        namespace = _safe_namespace(namespace)
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO turns(id, namespace, session_id, user_content, assistant_content, created_at, metadata) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (tid, namespace, session_id, user_content, assistant_content, ts, json.dumps(metadata or {}, ensure_ascii=False)),
            )
            conn.execute(
                "INSERT INTO turns_fts(id, namespace, session_id, content) VALUES (?, ?, ?, ?)",
                (tid, namespace, session_id, f"User: {user_content}\nAssistant: {assistant_content}"),
            )
        return {"id": tid, "created_at": ts}

    def search_turns(self, query: str, namespace: str = _DEFAULT_NAMESPACE, limit: int = 6) -> List[dict]:
        query = _clean_text(query, 500)
        namespace = _safe_namespace(namespace)
        limit = max(1, min(int(limit or 6), 20))
        if not query:
            with self._lock, self._connect() as conn:
                rows = conn.execute(
                    "SELECT * FROM turns WHERE namespace = ? ORDER BY created_at DESC LIMIT ?", (namespace, limit)
                ).fetchall()
            return [dict(r) for r in rows]
        fts_query = _fts_query(query)
        with self._lock, self._connect() as conn:
            try:
                rows = conn.execute(
                    """SELECT t.*, bm25(turns_fts) AS score
                       FROM turns_fts JOIN turns t ON t.id = turns_fts.id
                       WHERE turns_fts MATCH ? AND t.namespace = ?
                       ORDER BY score ASC LIMIT ?""",
                    (fts_query, namespace, limit),
                ).fetchall()
            except sqlite3.OperationalError:
                rows = conn.execute(
                    """SELECT *, 0 AS score FROM turns
                       WHERE namespace = ? AND (user_content LIKE ? OR assistant_content LIKE ?)
                       ORDER BY created_at DESC LIMIT ?""",
                    (namespace, f"%{query}%", f"%{query}%", limit),
                ).fetchall()
        return [dict(r) for r in rows]

    def upsert_peer(self, handle: str, namespace: str = _DEFAULT_NAMESPACE, role: str = "user", metadata: Optional[dict] = None) -> dict:
        handle = _clean_text(handle or "default", 120)
        if not handle:
            raise ValueError("peer handle is required")
        namespace = _safe_namespace(namespace)
        role = _clean_text(role or "user", 64)
        ts = _now()
        with self._lock, self._connect() as conn:
            existing = conn.execute("SELECT * FROM peers WHERE namespace = ? AND handle = ?", (namespace, handle)).fetchone()
            if existing:
                conn.execute(
                    "UPDATE peers SET role = ?, updated_at = ?, metadata = ? WHERE id = ?",
                    (role, ts, json.dumps(metadata or {}, ensure_ascii=False), existing["id"]),
                )
                row = conn.execute("SELECT * FROM peers WHERE id = ?", (existing["id"],)).fetchone()
            else:
                pid = f"peer_{uuid.uuid4().hex[:12]}"
                conn.execute(
                    "INSERT INTO peers(id, namespace, handle, role, created_at, updated_at, metadata) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (pid, namespace, handle, role, ts, ts, json.dumps(metadata or {}, ensure_ascii=False)),
                )
                row = conn.execute("SELECT * FROM peers WHERE id = ?", (pid,)).fetchone()
        return dict(row)

    def upsert_session(self, session_id: str, namespace: str = _DEFAULT_NAMESPACE, title: str = "", metadata: Optional[dict] = None) -> dict:
        session_id = _clean_text(session_id or f"session_{uuid.uuid4().hex[:12]}", 160)
        namespace = _safe_namespace(namespace)
        title = _clean_text(title, 240)
        ts = _now()
        with self._lock, self._connect() as conn:
            existing = conn.execute("SELECT * FROM memory_sessions WHERE id = ? AND namespace = ?", (session_id, namespace)).fetchone()
            if existing:
                conn.execute(
                    "UPDATE memory_sessions SET title = COALESCE(NULLIF(?, ''), title), updated_at = ?, metadata = ? WHERE id = ? AND namespace = ?",
                    (title, ts, json.dumps(metadata or {}, ensure_ascii=False), session_id, namespace),
                )
            else:
                conn.execute(
                    "INSERT INTO memory_sessions(id, namespace, title, created_at, updated_at, metadata) VALUES (?, ?, ?, ?, ?, ?)",
                    (session_id, namespace, title, ts, ts, json.dumps(metadata or {}, ensure_ascii=False)),
                )
            row = conn.execute("SELECT * FROM memory_sessions WHERE id = ? AND namespace = ?", (session_id, namespace)).fetchone()
        return dict(row)

    def add_message(self, content: str, namespace: str = _DEFAULT_NAMESPACE, session_id: str = "",
                    peer_id: str = "", role: str = "user", metadata: Optional[dict] = None) -> dict:
        content = _clean_text(content)
        if not content:
            raise ValueError("message content is required")
        namespace = _safe_namespace(namespace)
        role = _clean_text(role or "user", 64)
        session_id = _clean_text(session_id or "", 160)
        peer_id = _clean_text(peer_id or "", 120)
        mid = f"msg_{uuid.uuid4().hex[:12]}"
        ts = _now()
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO messages(id, namespace, session_id, peer_id, role, content, created_at, metadata) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (mid, namespace, session_id, peer_id, role, content, ts, json.dumps(metadata or {}, ensure_ascii=False)),
            )
            conn.execute(
                "INSERT INTO messages_fts(id, namespace, session_id, peer_id, role, content) VALUES (?, ?, ?, ?, ?, ?)",
                (mid, namespace, session_id, peer_id, role, content),
            )
        return {"id": mid, "namespace": namespace, "session_id": session_id, "peer_id": peer_id, "role": role, "content": content, "created_at": ts}

    def search_messages(self, query: str, namespace: str = _DEFAULT_NAMESPACE, limit: int = 8) -> List[dict]:
        query = _clean_text(query, 500)
        namespace = _safe_namespace(namespace)
        limit = max(1, min(int(limit or 8), 25))
        if not query:
            with self._lock, self._connect() as conn:
                rows = conn.execute(
                    "SELECT * FROM messages WHERE namespace = ? ORDER BY created_at DESC LIMIT ?", (namespace, limit)
                ).fetchall()
            return [dict(r) for r in rows]
        fts_query = _fts_query(query)
        with self._lock, self._connect() as conn:
            try:
                rows = conn.execute(
                    """SELECT m.*, bm25(messages_fts) AS score
                       FROM messages_fts JOIN messages m ON m.id = messages_fts.id
                       WHERE messages_fts MATCH ? AND m.namespace = ?
                       ORDER BY score ASC LIMIT ?""",
                    (fts_query, namespace, limit),
                ).fetchall()
            except sqlite3.OperationalError:
                rows = conn.execute(
                    """SELECT *, 0 AS score FROM messages
                       WHERE namespace = ? AND content LIKE ?
                       ORDER BY created_at DESC LIMIT ?""",
                    (namespace, f"%{query}%", limit),
                ).fetchall()
        return [dict(r) for r in rows]

    def add_conclusion(self, content: str, namespace: str = _DEFAULT_NAMESPACE, session_id: str = "",
                       peer_id: str = "", scope: str = "workspace", confidence: float = 0.7,
                       metadata: Optional[dict] = None, *, certainty: Any = "", premises: Any = None,
                       support_summary: Any = "", caveats: Any = "", supersedes: Any = "",
                       extraction_method: Any = "", review_required: Any = None) -> dict:
        content = _clean_text(content, 4000)
        if not content:
            raise ValueError("conclusion content is required")
        namespace = _safe_namespace(namespace)
        scope = _clean_text(scope or "workspace", 64)
        if scope not in {"workspace", "peer", "session", "message"}:
            scope = "workspace"
        metadata = _normalize_conclusion_metadata(
            metadata,
            certainty=certainty,
            premises=premises,
            support_summary=support_summary,
            caveats=caveats,
            supersedes=supersedes,
            extraction_method=extraction_method,
            review_required=review_required,
        )
        cid = f"con_{uuid.uuid4().hex[:12]}"
        ts = _now()
        with self._lock, self._connect() as conn:
            conn.execute(
                """INSERT INTO conclusions(id, namespace, session_id, peer_id, scope, content, confidence, status, created_at, updated_at, metadata)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?)""",
                (cid, namespace, _clean_text(session_id, 160), _clean_text(peer_id, 120), scope, content,
                 float(confidence), ts, ts, json.dumps(metadata, ensure_ascii=False, sort_keys=True)),
            )
            conn.execute(
                "INSERT INTO conclusions_fts(id, namespace, session_id, peer_id, scope, content) VALUES (?, ?, ?, ?, ?, ?)",
                (cid, namespace, _clean_text(session_id, 160), _clean_text(peer_id, 120), scope, content),
            )
            row = conn.execute("SELECT * FROM conclusions WHERE id = ?", (cid,)).fetchone()
        return dict(row)

    def update_conclusion_status(self, conclusion_id: str, status: str = "archived") -> dict:
        if status not in {"active", "archived", "deleted"}:
            raise ValueError("status must be active, archived, or deleted")
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM conclusions WHERE id = ?", (conclusion_id,)).fetchone()
            if not row:
                raise ValueError(f"conclusion not found: {conclusion_id}")
            conn.execute("UPDATE conclusions SET status = ?, updated_at = ? WHERE id = ?", (status, _now(), conclusion_id))
            conn.execute("DELETE FROM conclusions_fts WHERE id = ?", (conclusion_id,))
            if status == "active":
                refreshed = conn.execute("SELECT * FROM conclusions WHERE id = ?", (conclusion_id,)).fetchone()
                conn.execute(
                    "INSERT INTO conclusions_fts(id, namespace, session_id, peer_id, scope, content) VALUES (?, ?, ?, ?, ?, ?)",
                    (refreshed["id"], refreshed["namespace"], refreshed["session_id"] or "", refreshed["peer_id"] or "", refreshed["scope"], refreshed["content"]),
                )
            updated = conn.execute("SELECT * FROM conclusions WHERE id = ?", (conclusion_id,)).fetchone()
        return dict(updated)

    def search_conclusions(self, query: str, namespace: str = _DEFAULT_NAMESPACE, limit: int = 8) -> List[dict]:
        query = _clean_text(query, 500)
        namespace = _safe_namespace(namespace)
        limit = max(1, min(int(limit or 8), 25))
        fts_query = _fts_query(query)
        with self._lock, self._connect() as conn:
            try:
                rows = conn.execute(
                    """SELECT c.*, bm25(conclusions_fts) AS score
                       FROM conclusions_fts JOIN conclusions c ON c.id = conclusions_fts.id
                       WHERE conclusions_fts MATCH ? AND c.namespace = ? AND c.status = 'active'
                       ORDER BY score ASC, c.confidence DESC LIMIT ?""",
                    (fts_query, namespace, limit),
                ).fetchall()
            except sqlite3.OperationalError:
                rows = conn.execute(
                    """SELECT *, 0 AS score FROM conclusions
                       WHERE namespace = ? AND status = 'active' AND content LIKE ?
                       ORDER BY confidence DESC, updated_at DESC LIMIT ?""",
                    (namespace, f"%{query}%", limit),
                ).fetchall()
        return [dict(r) for r in rows]

    def extract_conclusions(self, namespace: str = _DEFAULT_NAMESPACE, session_id: str = "",
                            peer_id: str = "", limit: int = 24, dry_run: bool = False) -> dict:
        """Phase 2 deterministic extractor for explicit/deductive conclusions.

        Stores only narrow explicit user statements and simple one-message
        deductive claims. Inductive/abductive inference remains outside this path.
        """
        namespace = _safe_namespace(namespace)
        session_id = _clean_text(session_id or "", 160)
        peer_id = _clean_text(peer_id or "", 120)
        limit = max(1, min(int(limit or 24), 100))
        where = ["namespace = ?"]
        params: list[Any] = [namespace]
        if session_id:
            where.append("session_id = ?")
            params.append(session_id)
        if peer_id:
            where.append("peer_id = ?")
            params.append(peer_id)
        sql = f"SELECT * FROM messages WHERE {' AND '.join(where)} ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        with self._lock, self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        rows = list(reversed(rows))
        proposals: list[dict] = []
        seen: set[str] = set()
        for row in rows:
            for proposal in _extract_reasoned_conclusions_from_message(dict(row)):
                key = proposal["content"].lower()
                if key in seen:
                    continue
                seen.add(key)
                proposals.append(proposal)

        created: list[dict] = []
        skipped_duplicates = 0
        if not dry_run:
            for proposal in proposals:
                with self._lock, self._connect() as conn:
                    existing = conn.execute(
                        """SELECT id FROM conclusions
                           WHERE namespace = ? AND status != 'deleted' AND content = ? LIMIT 1""",
                        (namespace, proposal["content"]),
                    ).fetchone()
                if existing:
                    skipped_duplicates += 1
                    continue
                created.append(self.add_conclusion(
                    proposal["content"], namespace=namespace,
                    session_id=proposal.get("session_id", ""), peer_id=proposal.get("peer_id", ""),
                    scope=proposal.get("scope", "workspace"), confidence=proposal.get("confidence", 0.75),
                    certainty=proposal.get("certainty", "explicit"), premises=proposal.get("premises", []),
                    support_summary=proposal.get("support_summary", ""), caveats=proposal.get("caveats", ""),
                    extraction_method="deterministic", review_required=proposal.get("review_required", False),
                    metadata={"source": "extract_conclusions", "extractor_version": "phase2_v0"},
                ))
        return {
            "namespace": namespace,
            "session_id": session_id,
            "peer_id": peer_id,
            "inspected_messages": len(rows),
            "proposed_conclusions": len(proposals),
            "created_conclusions": len(created),
            "skipped_duplicates": skipped_duplicates,
            "dry_run": bool(dry_run),
            "proposals": proposals,
            "conclusions": created,
        }

    def build_representation(self, namespace: str = _DEFAULT_NAMESPACE, peer_id: str = "", kind: str = "peer_context", limit: int = 12) -> dict:
        namespace = _safe_namespace(namespace)
        peer_id = _clean_text(peer_id or "", 120)
        kind = _clean_text(kind or "peer_context", 64)
        with self._lock, self._connect() as conn:
            if peer_id:
                rows = conn.execute(
                    """SELECT content, confidence, created_at FROM conclusions
                       WHERE namespace = ? AND status = 'active' AND (peer_id = ? OR scope = 'workspace')
                       ORDER BY confidence DESC, updated_at DESC LIMIT ?""",
                    (namespace, peer_id, max(1, min(int(limit or 12), 25))),
                ).fetchall()
            else:
                rows = conn.execute(
                    """SELECT content, confidence, created_at FROM conclusions
                       WHERE namespace = ? AND status = 'active'
                       ORDER BY confidence DESC, updated_at DESC LIMIT ?""",
                    (namespace, max(1, min(int(limit or 12), 25))),
                ).fetchall()
        content = "\n".join(f"- {r['content']}" for r in rows) or "No active conclusions yet."
        rid = f"repr_{uuid.uuid4().hex[:12]}"
        ts = _now()
        with self._lock, self._connect() as conn:
            existing = conn.execute(
                "SELECT id FROM representations WHERE namespace = ? AND peer_id = ? AND kind = ?",
                (namespace, peer_id, kind),
            ).fetchone()
            if existing:
                rid = existing["id"]
                conn.execute(
                    "UPDATE representations SET content = ?, source_count = ?, updated_at = ? WHERE id = ?",
                    (content, len(rows), ts, rid),
                )
            else:
                conn.execute(
                    "INSERT INTO representations(id, namespace, peer_id, kind, content, source_count, created_at, updated_at, metadata) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (rid, namespace, peer_id, kind, content, len(rows), ts, ts, json.dumps({"source": "build_representation"}, ensure_ascii=False)),
                )
            row = conn.execute("SELECT * FROM representations WHERE id = ?", (rid,)).fetchone()
        return dict(row)

    def graph_context(self, query: str, namespace: str = _DEFAULT_NAMESPACE, limit: int = 8) -> dict:
        ns = _safe_namespace(namespace)
        return {
            "namespace": ns,
            "memories": self.search_memories(query, namespace=ns, limit=limit),
            "conclusions": self.search_conclusions(query, namespace=ns, limit=limit),
            "messages": self.search_messages(query, namespace=ns, limit=min(5, limit)),
            "turns": self.search_turns(query, namespace=ns, limit=min(5, limit)),
        }

    def reason_context(self, query: str, namespace: str = _DEFAULT_NAMESPACE, limit: int = 8) -> dict:
        """Read-only evidence-backed context assembly for task prompts.

        Unlike extract/dream, this method never writes. It ranks existing
        conclusions by certainty/evidence, then includes supporting durable
        memories and raw messages for auditability.
        """
        query = _clean_text(query, 500)
        ns = _safe_namespace(namespace)
        limit = max(1, min(int(limit or 8), 20))
        conclusion_rows = self.search_conclusions(query, namespace=ns, limit=max(limit * 2, 8))
        ranked = [_format_reasoned_item(row) for row in conclusion_rows]
        ranked.sort(key=lambda item: (item["rank"], item["confidence"], item["created_at"]), reverse=True)
        ranked = ranked[:limit]
        memories = self.search_memories(query, namespace=ns, limit=limit, update_usage=False)
        messages = self.search_messages(query, namespace=ns, limit=min(5, limit))
        turns = self.search_turns(query, namespace=ns, limit=min(5, limit))
        what_we_know = [item["content"] for item in ranked if item["certainty"] in {"explicit", "deductive"}]
        if len(what_we_know) < limit:
            what_we_know.extend(m["content"] for m in memories[: max(0, limit - len(what_we_know))])
        why = [item["support_summary"] for item in ranked if item.get("support_summary")]
        caveats = [item["caveats"] for item in ranked if item.get("caveats")]
        caveats.extend(f"Review required: {item['content']}" for item in ranked if item.get("review_required"))
        evidence = []
        for item in ranked:
            for premise in item.get("evidence", []):
                evidence.append({"conclusion_id": item["id"], **premise})
        return {
            "namespace": ns,
            "query": query,
            "read_only": True,
            "ranked_context": ranked,
            "what_we_know": what_we_know[:limit],
            "why": why[:limit],
            "caveats": caveats[:limit],
            "evidence": evidence[: max(limit * 2, 6)],
            "memories": memories,
            "messages": messages,
            "turns": turns,
        }

    def dream_cycle(self, namespace: str = _DEFAULT_NAMESPACE, peer_id: str = "", limit: int = 24) -> dict:
        """Consolidate recent raw messages into conclusions and representations.

        This is intentionally local/deterministic: no cloud calls, no hidden model
        dependency, and no cross-namespace reads. It is a safe "dream" pass that
        turns recent evidence into reviewable graph-style conclusions, then
        refreshes the peer/workspace representation card.
        """
        namespace = _safe_namespace(namespace)
        peer_id = _clean_text(peer_id or "", 120)
        limit = max(1, min(int(limit or 24), 100))
        with self._lock, self._connect() as conn:
            if peer_id:
                rows = conn.execute(
                    """SELECT * FROM messages
                       WHERE namespace = ? AND peer_id = ?
                       ORDER BY created_at DESC LIMIT ?""",
                    (namespace, peer_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """SELECT * FROM messages
                       WHERE namespace = ?
                       ORDER BY created_at DESC LIMIT ?""",
                    (namespace, limit),
                ).fetchall()
        rows = list(reversed(rows))
        # Dreaming should consolidate real conversational evidence, not smoke tests,
        # exact-reply verifications, or bridge health probes.
        noise = _noise_regex()
        rows = [r for r in rows if not noise.search(r["content"] or "")]
        # Do not dream from a single one-off request, or from unrelated messages
        # pulled across sessions. Prefer the most recent session/topic cluster with
        # at least two non-noise messages.
        grouped: dict[str, list[sqlite3.Row]] = {}
        order: list[str] = []
        for row in rows:
            key = row["session_id"] or "__workspace__"
            if key not in grouped:
                grouped[key] = []
                order.append(key)
            grouped[key].append(row)
        dream_rows: list[sqlite3.Row] = []
        for key in reversed(order):
            if len(grouped[key]) >= 2:
                dream_rows = grouped[key]
                break
        created: list[dict] = []
        if dream_rows:
            conclusion_text = _dream_conclusion_text(dream_rows)
            # Avoid creating the exact same dream conclusion repeatedly.
            with self._lock, self._connect() as conn:
                existing = conn.execute(
                    """SELECT id FROM conclusions
                       WHERE namespace = ? AND status != 'deleted' AND content = ? LIMIT 1""",
                    (namespace, conclusion_text),
                ).fetchone()
            if not existing:
                session_id = dream_rows[-1]["session_id"] or ""
                created.append(self.add_conclusion(
                    conclusion_text, namespace=namespace, session_id=session_id, peer_id=peer_id,
                    scope="peer" if peer_id else "workspace", confidence=0.62,
                    certainty="inductive",
                    premises=[{"type": "message", "id": r["id"], "quote": _clean_text(r["content"], 180)} for r in dream_rows[-10:]],
                    support_summary=f"Local deterministic dream pass found a repeated pattern across {len(dream_rows)} recent messages.",
                    extraction_method="dream_cycle",
                    review_required=True,
                    metadata={
                        "source": "dream_cycle",
                        "message_count": len(dream_rows),
                        "message_ids": [r["id"] for r in dream_rows[-10:]],
                    },
                ))
        representation = self.build_representation(
            namespace=namespace, peer_id=peer_id, kind="dream_context" if peer_id else "workspace_dream", limit=16
        )
        return {
            "namespace": namespace,
            "peer_id": peer_id,
            "inspected_messages": len(rows),
            "dreamed_messages": len(dream_rows),
            "created_conclusions": len(created),
            "conclusions": created,
            "representation": representation,
        }

    def cleanup_noise(self, namespace: str = _DEFAULT_NAMESPACE) -> dict:
        """Archive/reject obvious smoke/tool fragments before dreaming."""
        namespace = _safe_namespace(namespace)
        noise = _noise_regex()
        ts = _now()
        rejected: list[str] = []
        archived: list[str] = []
        deleted_representations: list[str] = []
        with self._lock, self._connect() as conn:
            for row in conn.execute(
                "SELECT * FROM review_queue WHERE namespace = ? AND status = 'pending'", (namespace,)
            ).fetchall():
                content = row["content"] or ""
                proposed_type = row["proposed_type"] or ""
                if noise.search(content) or (proposed_type == "infrastructure" and len(content) < 80):
                    try:
                        meta = json.loads(row["metadata"] or "{}")
                    except Exception:
                        meta = {}
                    meta["cleanup_reason"] = "auto dream cleanup rejected obvious smoke/tool/task fragment"
                    conn.execute(
                        "UPDATE review_queue SET status='rejected', reviewed_at=?, metadata=? WHERE id=?",
                        (ts, json.dumps(meta, ensure_ascii=False), row["id"]),
                    )
                    rejected.append(row["id"])
            for row in conn.execute(
                "SELECT * FROM conclusions WHERE namespace = ? AND status = 'active'", (namespace,)
            ).fetchall():
                if noise.search(row["content"] or ""):
                    try:
                        meta = json.loads(row["metadata"] or "{}")
                    except Exception:
                        meta = {}
                    meta["cleanup_reason"] = "auto dream cleanup archived noisy conclusion"
                    conn.execute(
                        "UPDATE conclusions SET status='archived', updated_at=?, metadata=? WHERE id=?",
                        (ts, json.dumps(meta, ensure_ascii=False), row["id"]),
                    )
                    conn.execute("DELETE FROM conclusions_fts WHERE id=?", (row["id"],))
                    archived.append(row["id"])
            for row in conn.execute(
                "SELECT * FROM representations WHERE namespace = ?", (namespace,)
            ).fetchall():
                if noise.search(row["content"] or ""):
                    conn.execute("DELETE FROM representations WHERE id=?", (row["id"],))
                    deleted_representations.append(row["id"])
        return {
            "namespace": namespace,
            "rejected": len(rejected),
            "archived": len(archived),
            "deleted_representations": len(deleted_representations),
        }

    def cleanup_memory_hygiene(self, namespace: str = _DEFAULT_NAMESPACE, *, dry_run: bool = True) -> dict:
        """Conservatively reject noisy/duplicate proposals and archive duplicate durable memories.

        This is intentionally review-safe: it never auto-approves proposals and
        never hard-deletes memories.  Applying the cleanup changes only obvious
        pending review noise/duplicates to rejected and duplicate active durable
        memories to archived so operators can audit/reverse if needed.
        """
        namespace = _safe_namespace(namespace)
        dry_run = bool(dry_run)
        noise = _noise_regex()
        ts = _now()
        rejected_proposals: list[dict] = []
        archived_memories: list[dict] = []
        with self._lock, self._connect() as conn:
            active_memories = [dict(r) for r in conn.execute(
                "SELECT * FROM memories WHERE namespace = ? AND status = 'active'", (namespace,)
            ).fetchall()]
            active_keys = {_memory_cleanup_key(r.get("content") or "") for r in active_memories}
            seen_proposals: dict[str, str] = {}
            proposals = [dict(r) for r in conn.execute(
                "SELECT * FROM review_queue WHERE namespace = ? AND status = 'pending' ORDER BY created_at ASC", (namespace,)
            ).fetchall()]
            for row in proposals:
                content = row.get("content") or ""
                proposed_type = row.get("proposed_type") or ""
                key = _memory_cleanup_key(content)
                reason = _proposal_cleanup_reason(row, active_keys, seen_proposals, noise)
                if reason:
                    rejected_proposals.append({"id": row["id"], "reason": reason})
                    if not dry_run:
                        try:
                            meta = json.loads(row.get("metadata") or "{}")
                        except Exception:
                            meta = {}
                        meta["cleanup_reason"] = f"memory_hygiene rejected {reason}"
                        conn.execute(
                            "UPDATE review_queue SET status='rejected', reviewed_at=?, metadata=? WHERE id=?",
                            (ts, json.dumps(meta, ensure_ascii=False), row["id"]),
                        )
                elif key:
                    seen_proposals[key] = row["id"]

            grouped: dict[tuple[str, str], list[dict]] = {}
            for row in active_memories:
                grouped.setdefault((row.get("memory_type") or "fact", _memory_cleanup_key(row.get("content") or "")), []).append(row)
            duplicate_sets: list[list[dict]] = [rows for (_type, key), rows in grouped.items() if key and len(rows) > 1]

            # Also catch very close variants within the same memory type, but only
            # when the word overlap is high enough to be safely considered duplicate.
            for memory_type in sorted({r.get("memory_type") or "fact" for r in active_memories}):
                type_rows = [r for r in active_memories if (r.get("memory_type") or "fact") == memory_type]
                used: set[str] = {r["id"] for group in duplicate_sets for r in group}
                for row in type_rows:
                    if row["id"] in used:
                        continue
                    group = [row]
                    for other in type_rows:
                        if other["id"] == row["id"] or other["id"] in used:
                            continue
                        if _near_duplicate_memory(row.get("content") or "", other.get("content") or ""):
                            group.append(other)
                    if len(group) > 1:
                        duplicate_sets.append(group)
                        used.update(r["id"] for r in group)

            for group in duplicate_sets:
                keep = sorted(
                    group,
                    key=lambda r: (
                        float(r.get("importance") or 0.0),
                        float(r.get("confidence") or 0.0),
                        len(r.get("content") or ""),
                        r.get("updated_at") or "",
                    ),
                    reverse=True,
                )[0]
                for row in group:
                    if row["id"] == keep["id"]:
                        continue
                    archived_memories.append({"id": row["id"], "kept_id": keep["id"], "reason": "duplicate_active_memory"})
                    if not dry_run:
                        try:
                            meta = json.loads(row.get("metadata") or "{}")
                        except Exception:
                            meta = {}
                        meta["cleanup_reason"] = "memory_hygiene archived duplicate active memory"
                        meta["duplicate_of"] = keep["id"]
                        conn.execute(
                            "UPDATE memories SET status='archived', updated_at=?, metadata=? WHERE id=?",
                            (ts, json.dumps(meta, ensure_ascii=False), row["id"]),
                        )
                        conn.execute("DELETE FROM memories_fts WHERE id=?", (row["id"],))
        return {
            "namespace": namespace,
            "dry_run": dry_run,
            "rejected_proposals": len(rejected_proposals),
            "archived_memories": len(archived_memories),
            "proposal_actions": rejected_proposals[:50],
            "memory_actions": archived_memories[:50],
        }

    def auto_dream_state(self, namespace: str = _DEFAULT_NAMESPACE) -> dict:
        namespace = _safe_namespace(namespace)
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT metadata FROM workspaces WHERE namespace=?", (namespace,)).fetchone()
        try:
            return json.loads((row["metadata"] if row else "") or "{}")
        except Exception:
            return {}

    def record_auto_dream(self, namespace: str = _DEFAULT_NAMESPACE, result: Optional[dict] = None) -> None:
        namespace = _safe_namespace(namespace)
        ts = _now()
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT id, metadata FROM workspaces WHERE namespace=?", (namespace,)).fetchone()
            try:
                meta = json.loads((row["metadata"] if row else "") or "{}")
            except Exception:
                meta = {}
            meta["last_auto_dream_at"] = ts
            meta["last_auto_dream"] = result or {}
            if row:
                conn.execute("UPDATE workspaces SET updated_at=?, metadata=? WHERE namespace=?", (ts, json.dumps(meta, ensure_ascii=False), namespace))
            else:
                conn.execute(
                    "INSERT INTO workspaces(id, namespace, created_at, updated_at, metadata) VALUES (?, ?, ?, ?, ?)",
                    (f"ws_{namespace}", namespace, ts, ts, json.dumps(meta, ensure_ascii=False)),
                )

    def self_maintain(self, namespace: str = _DEFAULT_NAMESPACE, assistant_handle: str = "default", limit: int = 48) -> dict:
        """Run the cron-style maintenance locally for this provider's own namespace."""
        namespace = _safe_namespace(namespace)
        assistant_handle = _clean_text(assistant_handle or "default", 120) or "default"
        cleanup = self.cleanup_noise(namespace)
        assistant_peer = self.upsert_peer(assistant_handle, namespace, role="assistant", metadata={"source": "self_maintain"})
        workspace_dream = self.dream_cycle(namespace=namespace, limit=limit)
        peer_dream = self.dream_cycle(namespace=namespace, peer_id=assistant_peer["id"], limit=limit)
        result = {
            "namespace": namespace,
            "assistant_peer_id": assistant_peer["id"],
            "cleanup": cleanup,
            "workspace_dream": workspace_dream,
            "peer_dream": peer_dream,
        }
        self.record_auto_dream(namespace, result)
        return result

    def add_proposal(self, content: str, namespace: str, proposed_type: str, evidence: str,
                     source_session: str = "", confidence: float = 0.5, metadata: Optional[dict] = None) -> dict:
        content = _clean_text(content, 2000)
        if not content:
            raise ValueError("proposal content is required")
        namespace = _safe_namespace(namespace)
        proposed_type = _safe_type(proposed_type)
        guard = _memory_guard(content, namespace=namespace, memory_type=proposed_type)
        metadata = dict(metadata or {})
        metadata["guard"] = guard
        status = "quarantined" if guard["quarantine"] else "pending"
        # Avoid flooding duplicate open proposals, including quarantined ones.
        with self._lock, self._connect() as conn:
            existing = conn.execute(
                """SELECT * FROM review_queue
                   WHERE namespace = ? AND status IN ('pending', 'quarantined') AND lower(content) = lower(?) LIMIT 1""",
                (namespace, content),
            ).fetchone()
            if existing:
                return dict(existing)
            pid = f"prop_{uuid.uuid4().hex[:12]}"
            ts = _now()
            conn.execute(
                """INSERT INTO review_queue(id, namespace, proposed_type, content, evidence, source_session,
                   status, confidence, created_at, metadata) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (pid, namespace, proposed_type, content, _clean_text(evidence, 4000), source_session, status, float(confidence), ts,
                 json.dumps(metadata, ensure_ascii=False)),
            )
            row = conn.execute("SELECT * FROM review_queue WHERE id = ?", (pid,)).fetchone()
        return dict(row)

    def list_proposals(self, namespace: str = _DEFAULT_NAMESPACE, status: str = "pending", limit: int = 20) -> List[dict]:
        namespace = _safe_namespace(namespace)
        limit = max(1, min(int(limit or 20), 100))
        if status not in {"pending", "quarantined", "approved", "rejected", "all"}:
            status = "pending"
        with self._lock, self._connect() as conn:
            if status == "all":
                rows = conn.execute(
                    "SELECT * FROM review_queue WHERE namespace = ? ORDER BY created_at DESC LIMIT ?", (namespace, limit)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM review_queue WHERE namespace = ? AND status = ? ORDER BY created_at DESC LIMIT ?",
                    (namespace, status, limit),
                ).fetchall()
        return [dict(r) for r in rows]

    def review_proposal(self, proposal_id: str, action: str) -> dict:
        action = (action or "").lower()
        if action not in {"approve", "reject"}:
            raise ValueError("action must be approve or reject")
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM review_queue WHERE id = ?", (proposal_id,)).fetchone()
            if not row:
                raise ValueError(f"proposal not found: {proposal_id}")
            status = "approved" if action == "approve" else "rejected"
            conn.execute("UPDATE review_queue SET status = ?, reviewed_at = ? WHERE id = ?", (status, _now(), proposal_id))
        result = dict(row)
        if action == "approve":
            mem = self.add_memory(
                result["content"], namespace=result["namespace"], memory_type=result["proposed_type"],
                source="review_queue", source_session=result.get("source_session") or "",
                confidence=float(result.get("confidence") or 0.6), importance=0.65,
                metadata={"proposal_id": proposal_id},
            )
            conclusion = self.add_conclusion(
                result["content"], namespace=result["namespace"], session_id=result.get("source_session") or "",
                scope="workspace", confidence=float(result.get("confidence") or 0.6),
                metadata={"proposal_id": proposal_id, "source": "review_queue"},
            )
            result["memory"] = mem
            result["conclusion"] = conclusion
        result["status"] = status
        return result

    def triage_review_queue(self, namespace: str = _DEFAULT_NAMESPACE, limit: int = 50, dry_run: bool = True) -> dict:
        """Triage pending proposals using conservative evidence/certainty rules."""
        namespace = _safe_namespace(namespace)
        limit = max(1, min(int(limit or 50), 200))
        noise = _noise_regex()
        with self._lock, self._connect() as conn:
            active_rows = conn.execute(
                "SELECT content FROM memories WHERE namespace = ? AND status = 'active'", (namespace,)
            ).fetchall()
            active_keys = {_memory_cleanup_key(r["content"] or "") for r in active_rows}
            rows = conn.execute(
                "SELECT * FROM review_queue WHERE namespace = ? AND status = 'pending' ORDER BY confidence DESC, created_at ASC LIMIT ?",
                (namespace, limit),
            ).fetchall()
        seen_proposals: dict[str, str] = {}
        decisions: list[dict] = []
        promoted: list[str] = []
        rejected: list[str] = []
        kept_review: list[str] = []
        created_memories: list[dict] = []
        created_conclusions: list[dict] = []

        for row_obj in rows:
            row = dict(row_obj)
            metadata = _loads_json_dict(row.get("metadata"))
            guard = metadata.get("guard") if isinstance(metadata.get("guard"), dict) else {}
            certainty = _safe_certainty(metadata.get("certainty") or metadata.get("reasoning_type") or "unspecified")
            key = _memory_cleanup_key(row.get("content") or "")
            cleanup_reason = _proposal_cleanup_reason(row, active_keys, seen_proposals, noise)
            seen_proposals.setdefault(key, row["id"])
            confidence = float(row.get("confidence") or 0.0)
            evidence_role = (row.get("evidence") or "").split(":", 1)[0].strip().lower()
            safe_guard = (not guard) or (float(guard.get("score", 0.0) or 0.0) < 0.5 and not guard.get("quarantine"))
            # Wording or a person's name is not evidence of user attribution.
            explicitish = certainty in {"explicit", "deductive"} or evidence_role == "user"
            # User-shaped claims may need review even without attribution; do
            # not discard them as task fragments or treat wording as proof.
            if cleanup_reason == "stale_task_fragment" and (
                explicitish or row.get("content", "").lower().startswith("the user ")
            ):
                cleanup_reason = ""
            if cleanup_reason:
                action = "reject"
                reason = cleanup_reason
            elif certainty in {"inductive", "abductive"}:
                action = "keep_review"
                reason = f"{certainty}_requires_human_review"
            elif confidence >= 0.65 and safe_guard and explicitish:
                action = "promote"
                reason = "safe_explicit_or_deductive_proposal"
            else:
                action = "keep_review"
                reason = "insufficient_certainty_or_confidence"
            decisions.append({
                "id": row["id"], "action": action, "reason": reason,
                "certainty": certainty, "confidence": confidence,
                "content": row.get("content", ""), "proposed_type": row.get("proposed_type", ""),
            })
            if dry_run:
                continue
            ts = _now()
            if action == "reject":
                metadata["triage"] = {"action": action, "reason": reason, "at": ts}
                with self._lock, self._connect() as conn:
                    conn.execute(
                        "UPDATE review_queue SET status = 'rejected', reviewed_at = ?, metadata = ? WHERE id = ?",
                        (ts, json.dumps(metadata, ensure_ascii=False, sort_keys=True), row["id"]),
                    )
                rejected.append(row["id"])
            elif action == "promote":
                metadata["triage"] = {"action": action, "reason": reason, "at": ts}
                with self._lock, self._connect() as conn:
                    conn.execute(
                        "UPDATE review_queue SET status = 'approved', reviewed_at = ?, metadata = ? WHERE id = ?",
                        (ts, json.dumps(metadata, ensure_ascii=False, sort_keys=True), row["id"]),
                    )
                premises = metadata.get("premises") or []
                if not premises and row.get("evidence"):
                    premises = [{"type": "proposal", "id": row["id"], "quote": _clean_text(row.get("evidence", ""), 240)}]
                mem = self.add_memory(
                    row["content"], namespace=namespace, memory_type=row.get("proposed_type") or "fact",
                    source="triage_review_queue", source_session=row.get("source_session") or "",
                    confidence=confidence, importance=max(0.65, min(0.95, confidence)),
                    metadata={"proposal_id": row["id"], "triage_reason": reason, "certainty": certainty},
                )
                conclusion = self.add_conclusion(
                    row["content"], namespace=namespace, session_id=row.get("source_session") or "",
                    scope="workspace", confidence=confidence,
                    certainty=certainty if certainty in {"explicit", "deductive"} else "explicit",
                    premises=premises,
                    support_summary=f"Promoted from review queue by conservative triage: {reason}.",
                    caveats="Triage promotes only high-confidence explicit/deductive-looking proposals; verify source if exact wording matters.",
                    extraction_method="deterministic", review_required=(certainty == "deductive"),
                    metadata={"proposal_id": row["id"], "source": "triage_review_queue", "triage_reason": reason},
                )
                promoted.append(row["id"])
                created_memories.append(mem)
                created_conclusions.append(conclusion)
            else:
                metadata["triage"] = {"action": action, "reason": reason, "at": ts, "review_required": True}
                with self._lock, self._connect() as conn:
                    conn.execute(
                        "UPDATE review_queue SET metadata = ? WHERE id = ?",
                        (json.dumps(metadata, ensure_ascii=False, sort_keys=True), row["id"]),
                    )
                kept_review.append(row["id"])
        return {
            "namespace": namespace,
            "dry_run": bool(dry_run),
            "inspected": len(rows),
            "would_promote": sum(1 for d in decisions if d["action"] == "promote"),
            "would_reject": sum(1 for d in decisions if d["action"] == "reject"),
            "would_keep_review": sum(1 for d in decisions if d["action"] == "keep_review"),
            "promoted": promoted,
            "rejected": rejected,
            "kept_review": kept_review,
            "created_memories": created_memories,
            "created_conclusions": created_conclusions,
            "decisions": decisions,
        }

    def counts(self) -> dict:
        with self._lock, self._connect() as conn:
            memories = conn.execute("SELECT namespace, status, count(*) c FROM memories GROUP BY namespace, status").fetchall()
            proposals = conn.execute("SELECT namespace, status, count(*) c FROM review_queue GROUP BY namespace, status").fetchall()
            turns = conn.execute("SELECT namespace, count(*) c FROM turns GROUP BY namespace").fetchall()
            workspaces = conn.execute("SELECT namespace, count(*) c FROM workspaces GROUP BY namespace").fetchall()
            peers = conn.execute("SELECT namespace, count(*) c FROM peers GROUP BY namespace").fetchall()
            sessions = conn.execute("SELECT namespace, count(*) c FROM memory_sessions GROUP BY namespace").fetchall()
            messages = conn.execute("SELECT namespace, count(*) c FROM messages GROUP BY namespace").fetchall()
            conclusions = conn.execute("SELECT namespace, status, count(*) c FROM conclusions GROUP BY namespace, status").fetchall()
            representations = conn.execute("SELECT namespace, kind, count(*) c FROM representations GROUP BY namespace, kind").fetchall()
        return {
            "db_path": str(self.db_path),
            "memories": [dict(r) for r in memories],
            "proposals": [dict(r) for r in proposals],
            "turns": [dict(r) for r in turns],
            "graph": {
                "workspaces": [dict(r) for r in workspaces],
                "peers": [dict(r) for r in peers],
                "sessions": [dict(r) for r in sessions],
                "messages": [dict(r) for r in messages],
                "conclusions": [dict(r) for r in conclusions],
                "representations": [dict(r) for r in representations],
            },
        }


def _extract_proposals_from_messages(messages: Iterable[Dict[str, Any]], namespace: str, session_id: str) -> List[dict]:
    """Heuristic, review-first extraction.  It proposes; it does not persist facts."""
    proposals: List[dict] = []
    seen: set[str] = set()
    patterns = [
        ("preference", re.compile(r"\b(?:i|we)\s+(?:prefer|like|want|need)\s+(.{8,180})", re.I)),
        ("decision", re.compile(r"\b(?:we decided|decision:|decided to)\s+(.{8,180})", re.I)),
        ("fact", re.compile(r"\b(?:remember(?: this)?|please remember)[:\s]+(.{8,220})", re.I)),
        ("infrastructure", re.compile(r"\b(?:host|service|path|port|ip|profile|cron job)\b.{0,180}", re.I)),
    ]
    for msg in messages:
        role = msg.get("role") or ""
        if role not in {"user", "assistant"}:
            continue
        content = _clean_text(msg.get("content") or "", 4000)
        if not content:
            continue
        for proposed_type, pat in patterns:
            for m in pat.finditer(content):
                snippet = m.group(1) if m.groups() else m.group(0)
                snippet = _clean_text(snippet, 280).rstrip(" .")
                if len(snippet) < 12:
                    continue
                key = snippet.lower()
                if key in seen:
                    continue
                seen.add(key)
                proposals.append({
                    "content": snippet,
                    "namespace": namespace,
                    "proposed_type": proposed_type,
                    "evidence": f"{role}: {content[:500]}",
                    "source_session": session_id,
                    "confidence": 0.55 if proposed_type != "infrastructure" else 0.45,
                })
    return proposals[:25]


LOCAL_MEMORY_STORE_SCHEMA = {
    "name": "mann_memory_store",
    "description": "Store an explicit durable memory in private local Mann_Memory. Use only for stable facts/preferences/decisions the user would expect remembered.",
    "parameters": {
        "type": "object",
        "properties": {
            "content": {"type": "string", "description": "Durable memory content."},
            "namespace": {"type": "string", "description": "Isolation namespace; default default."},
            "memory_type": {"type": "string", "enum": sorted(_ALLOWED_TYPES), "description": "Memory category."},
            "importance": {"type": "number", "description": "0-1 importance; default 0.6."},
            "confidence": {"type": "number", "description": "0-1 confidence; default 0.7."},
        },
        "required": ["content"],
    },
}

LOCAL_MEMORY_SEARCH_SCHEMA = {
    "name": "mann_memory_search",
    "description": "Search private local long-term memories and optionally recent turn excerpts in a namespace.",
    "parameters": {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Search query."},
            "namespace": {"type": "string", "description": "Namespace; default default."},
            "limit": {"type": "integer", "description": "Max results, default 8."},
            "include_turns": {"type": "boolean", "description": "Also search synced conversation turns."},
        },
        "required": ["query"],
    },
}

LOCAL_MEMORY_CONTEXT_SCHEMA = {
    "name": "mann_memory_context",
    "description": "Return a concise context block for the current task from private Mann_Memory.",
    "parameters": {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Current user request/task."},
            "namespace": {"type": "string", "description": "Namespace; default default."},
            "limit": {"type": "integer", "description": "Max memories, default 8."},
        },
        "required": ["query"],
    },
}

LOCAL_MEMORY_REVIEW_SCHEMA = {
    "name": "mann_memory_review",
    "description": "Review proposed memories: list pending proposals, add a proposal, approve, or reject. Approved proposals become durable memories.",
    "parameters": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["list", "propose", "approve", "reject"]},
            "proposal_id": {"type": "string", "description": "Proposal ID for approve/reject."},
            "content": {"type": "string", "description": "Proposal content for propose."},
            "namespace": {"type": "string", "description": "Namespace; default default."},
            "memory_type": {"type": "string", "enum": sorted(_ALLOWED_TYPES), "description": "Proposal category."},
            "limit": {"type": "integer", "description": "List limit; default 20."},
            "status": {"type": "string", "enum": ["pending", "quarantined", "approved", "rejected", "all"], "description": "List filter for action=list; default pending."},
        },
        "required": ["action"],
    },
}

LOCAL_MEMORY_FORGET_SCHEMA = {
    "name": "mann_memory_forget",
    "description": "Archive/delete a specific private Mann_Memory by ID.",
    "parameters": {
        "type": "object",
        "properties": {
            "memory_id": {"type": "string", "description": "Memory ID."},
            "mode": {"type": "string", "enum": ["archive", "delete"], "description": "Archive by default; delete removes from active search."},
        },
        "required": ["memory_id"],
    },
}

LOCAL_MEMORY_HONCHO_SCHEMA = {
    "name": "mann_memory_graph",
    "description": "Local Graph-aligned primitives over SQLite: upsert peers/sessions, add messages/conclusions, build representations, or return combined context.",
    "parameters": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["upsert_peer", "upsert_session", "add_message", "add_conclusion", "extract_conclusions", "triage_review_queue", "build_representation", "dream", "cleanup", "cleanup_hygiene", "self_maintain", "context", "reason_context"]},
            "namespace": {"type": "string", "description": "Workspace namespace; default default."},
            "peer_handle": {"type": "string", "description": "Stable peer handle, e.g. user, assistant, workspace."},
            "peer_id": {"type": "string", "description": "Peer ID for messages/conclusions/representations."},
            "role": {"type": "string", "description": "Peer/message role."},
            "session_id": {"type": "string", "description": "Session identifier."},
            "title": {"type": "string", "description": "Session title."},
            "content": {"type": "string", "description": "Message or conclusion content."},
            "scope": {"type": "string", "enum": ["workspace", "peer", "session", "message"], "description": "Conclusion scope."},
            "confidence": {"type": "number", "description": "Conclusion confidence 0-1."},
            "certainty": {"type": "string", "enum": sorted(_ALLOWED_CERTAINTIES), "description": "Conclusion certainty/reasoning level for add_conclusion."},
            "premises": {
                "type": "array",
                "description": "Evidence/premise references for add_conclusion.",
                "items": {
                    "type": "object",
                    "properties": {
                        "type": {"type": "string", "enum": sorted(_ALLOWED_PREMISE_TYPES)},
                        "id": {"type": "string"},
                        "quote": {"type": "string"},
                    },
                    "required": ["type", "id"],
                },
            },
            "support_summary": {"type": "string", "description": "Brief why/how the conclusion is supported."},
            "caveats": {"type": "string", "description": "Limits or conditions that could make the conclusion stale/wrong."},
            "supersedes": {"type": "string", "description": "Prior conclusion ID superseded by this conclusion."},
            "extraction_method": {"type": "string", "enum": sorted(_ALLOWED_EXTRACTION_METHODS), "description": "How this conclusion was derived."},
            "review_required": {"type": "boolean", "description": "Whether a human should review before relying on/promoting this conclusion."},
            "kind": {"type": "string", "description": "Representation kind, default peer_context."},
            "query": {"type": "string", "description": "Context/search query."},
            "limit": {"type": "integer", "description": "Max results."},
            "dry_run": {"type": "boolean", "description": "For cleanup_hygiene, preview actions without applying; default true."},
        },
        "required": ["action"],
    },
}


LOCAL_MEMORY_MANAGE_SCHEMA = {
    "name": "mann_memory_manage",
    "description": "Inspect and control durable Mann_Memory contents: list, show, update, archive, or delete memories by ID.",
    "parameters": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["list", "show", "update", "archive", "delete"]},
            "memory_id": {"type": "string", "description": "Memory ID for show/update/archive/delete."},
            "namespace": {"type": "string", "description": "Namespace for list; default provider namespace."},
            "status": {"type": "string", "enum": ["active", "archived", "deleted", "all"], "description": "List status filter; default active."},
            "query": {"type": "string", "description": "Optional substring filter for list."},
            "limit": {"type": "integer", "description": "List limit; default 50, max 200."},
            "content": {"type": "string", "description": "Replacement content for update."},
            "memory_type": {"type": "string", "enum": sorted(_ALLOWED_TYPES), "description": "Replacement memory category for update."},
            "importance": {"type": "number", "description": "Replacement 0-1 importance for update."},
            "confidence": {"type": "number", "description": "Replacement 0-1 confidence for update."},
        },
        "required": ["action"],
    },
}


LOCAL_MEMORY_PORTABILITY_SCHEMA = {
    "name": "mann_memory_portability",
    "description": "Backup, export, restore, import, and inspect schema migration history for private Mann_Memory.",
    "parameters": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["export_jsonl", "backup_sqlite", "export_backup", "migrations", "restore_sqlite", "import_jsonl"]},
            "path": {"type": "string", "description": "Input or output file path."},
            "namespace": {"type": "string", "description": "Optional namespace filter/override."},
            "include_archived": {"type": "boolean", "description": "Export archived/deleted rows too; default true."},
            "dry_run": {"type": "boolean", "description": "For import_jsonl, preview duplicates/conflicts without writing; default true."},
            "overwrite": {"type": "boolean", "description": "For import_jsonl, replace existing rows with matching IDs; default false."},
        },
        "required": ["action"],
    },
}


LOCAL_MEMORY_STATUS_SCHEMA = {
    "name": "mann_memory_status",
    "description": "Show private local Mann_Memory database path and counts by namespace/status.",
    "parameters": {"type": "object", "properties": {}, "required": []},
}


class LocalSQLiteMemoryProvider(MemoryProvider):
    def __init__(self, config: Optional[dict] = None):
        self._config = config or {}
        self._store: Optional[_Store] = None
        self._session_id = ""
        self._namespace = _safe_namespace(self._config.get("namespace", _DEFAULT_NAMESPACE))
        self._context_limit = int(self._config.get("context_limit", _MAX_CONTEXT_RESULTS))
        self._sync_turns = str(self._config.get("sync_turns", "true")).lower() not in {"0", "false", "no"}
        self._auto_propose = str(self._config.get("auto_propose", "true")).lower() not in {"0", "false", "no"}
        self._auto_dream = str(self._config.get("auto_dream", "true")).lower() not in {"0", "false", "no"}
        self._auto_dream_interval_seconds = int(self._config.get("auto_dream_interval_seconds", 86400))
        self._auto_dream_limit = int(self._config.get("auto_dream_limit", 48))
        self._assistant_handle = _clean_text(self._config.get("assistant_handle", "default"), 120) or "default"
        self._initialized = False

    @property
    def name(self) -> str:
        return "mann_memory"

    def is_available(self) -> bool:
        return True

    def get_config_schema(self):
        try:
            from hermes_constants import display_hermes_home  # type: ignore[import-not-found]
            home_display = display_hermes_home()
        except ModuleNotFoundError:
            home_display = "~/.hermes"
        return [
            {"key": "db_path", "description": "SQLite database path", "default": f"{home_display}/mann-memory/memory.sqlite3"},
            {"key": "namespace", "description": "Default namespace", "default": "default"},
            {"key": "context_limit", "description": "Memories injected before each turn", "default": "8"},
            {"key": "sync_turns", "description": "Store turn excerpts locally", "default": "true", "choices": ["true", "false"]},
            {"key": "auto_propose", "description": "Create review proposals at session end", "default": "true", "choices": ["true", "false"]},
            {"key": "auto_dream", "description": "Run deterministic cleanup/dream maintenance opportunistically at session end", "default": "true", "choices": ["true", "false"]},
            {"key": "auto_dream_interval_seconds", "description": "Minimum seconds between automatic dream maintenance runs", "default": "86400"},
            {"key": "auto_dream_limit", "description": "Recent graph messages inspected by automatic dream maintenance", "default": "48"},
            {"key": "assistant_handle", "description": "Assistant peer handle used for automatic peer dreaming", "default": "default"},
        ]

    def save_config(self, values, hermes_home):
        config_path = Path(hermes_home) / "mann_memory.json"
        config_path.write_text(json.dumps(values or {}, indent=2), encoding="utf-8")
        # Keep plugin-specific config native, not under plugins.*; activation is still memory.provider.

    def _load_config_file(self, hermes_home: str) -> dict:
        path = Path(hermes_home) / "mann_memory.json"
        if not path.exists():
            return {}
        try:
            return json.loads(path.read_text(encoding="utf-8")) or {}
        except Exception as e:
            logger.warning("Failed reading mann_memory config %s: %s", path, e)
            return {}

    def initialize(self, session_id: str, **kwargs) -> None:
        hermes_home = kwargs.get("hermes_home")
        if not hermes_home:
            from hermes_constants import get_hermes_home
            hermes_home = str(get_hermes_home())
        file_config = self._load_config_file(str(hermes_home))
        merged = {**file_config, **self._config}
        self._namespace = _safe_namespace(merged.get("namespace", _DEFAULT_NAMESPACE))
        self._context_limit = max(1, min(int(merged.get("context_limit", _MAX_CONTEXT_RESULTS)), 20))
        self._sync_turns = str(merged.get("sync_turns", "true")).lower() not in {"0", "false", "no"}
        self._auto_propose = str(merged.get("auto_propose", "true")).lower() not in {"0", "false", "no"}
        self._auto_dream = str(merged.get("auto_dream", "true")).lower() not in {"0", "false", "no"}
        self._auto_dream_interval_seconds = max(0, int(merged.get("auto_dream_interval_seconds", 86400)))
        self._auto_dream_limit = max(1, min(int(merged.get("auto_dream_limit", 48)), 100))
        self._assistant_handle = _clean_text(merged.get("assistant_handle", "default"), 120) or "default"
        db_path = str(merged.get("db_path") or "$HERMES_HOME/mann-memory/memory.sqlite3")
        db_path = db_path.replace("$HERMES_HOME", str(hermes_home)).replace("${HERMES_HOME}", str(hermes_home))
        self._store = _Store(Path(db_path))
        self._session_id = session_id or ""
        self._initialized = True
        logger.info("Mann_Memory initialized at %s", db_path)

    def system_prompt_block(self) -> str:
        return (
            "Mann_Memory is active: private local SQLite memory with namespaces "
            "default and user-defined workspaces. Use mann_memory_search/context before "
            "answering questions that depend on past context. Do not mix namespaces unless explicitly requested."
        )

    def prefetch(self, query: str, *, session_id: str = "") -> str:
        if not self._store:
            return ""
        memories = self._store.search_memories(query, namespace=self._namespace, limit=self._context_limit)
        if not memories:
            return ""
        lines = ["Relevant Mann_Memory memories:"]
        for m in memories[: self._context_limit]:
            lines.append(f"- [{m['id']}; {m['memory_type']}; {m['namespace']}] {m['content']}")
        return "\n".join(lines)

    def sync_turn(
        self,
        user_content: str,
        assistant_content: str,
        *,
        session_id: str = "",
        messages: Optional[List[Dict[str, Any]]] = None,
        turn_author: Optional[Dict[str, Any]] = None,
    ) -> None:
        if not self._store or not self._sync_turns:
            return
        sid = session_id or self._session_id
        try:
            author = turn_author if isinstance(turn_author, dict) else {}
            author_id = _clean_text(author.get("id", ""), 160)
            author_name = _clean_text(author.get("name", ""), 120)
            author_is_bot = bool(author.get("is_bot", False))
            user_handle = author_name or author_id or "user"
            user_role = "bot" if author_is_bot else "user"
            turn_meta = {
                "provider": self.name,
                "turn_author": {"id": author_id, "name": author_name, "is_bot": author_is_bot},
            }
            self._store.add_turn(user_content, assistant_content, self._namespace, sid, turn_meta)
            self._store.upsert_session(sid, self._namespace, metadata={"provider": self.name, "source": "sync_turn"})
            user_peer = self._store.upsert_peer(
                user_handle,
                self._namespace,
                role=user_role,
                metadata={"source": "sync_turn", "turn_author": turn_meta["turn_author"]},
            )
            assistant_peer = self._store.upsert_peer(self._assistant_handle, self._namespace, role="assistant", metadata={"source": "sync_turn"})
            if _clean_text(user_content):
                self._store.add_message(user_content, self._namespace, sid, user_peer["id"], "user", {"source": "sync_turn", "turn_author": turn_meta["turn_author"]})
            if _clean_text(assistant_content):
                self._store.add_message(assistant_content, self._namespace, sid, assistant_peer["id"], "assistant", {"source": "sync_turn"})
            # Accept Hermes' current sync_turn(messages=...) API for compatibility.
            # Raw tool/message archives remain out of scope for this local provider unless explicitly designed.
            _ = messages
        except Exception as e:
            logger.warning("Mann_Memory sync_turn failed: %s", e)

    def _maybe_auto_dream(self, reason: str = "session_end") -> None:
        if not self._store or not self._auto_dream:
            return
        try:
            state = self._store.auto_dream_state(self._namespace)
            last = _parse_ts(state.get("last_auto_dream_at"))
            now_ts = datetime.now(timezone.utc).timestamp()
            if self._auto_dream_interval_seconds and last and (now_ts - last) < self._auto_dream_interval_seconds:
                return
            result = self._store.self_maintain(
                self._namespace, assistant_handle=self._assistant_handle, limit=self._auto_dream_limit
            )
            result["reason"] = reason
            self._store.record_auto_dream(self._namespace, result)
            logger.info(
                "Mann_Memory auto dream completed namespace=%s workspace_created=%s peer_created=%s",
                self._namespace,
                result.get("workspace_dream", {}).get("created_conclusions"),
                result.get("peer_dream", {}).get("created_conclusions"),
            )
        except Exception as e:
            logger.debug("Mann_Memory auto dream skipped/failed: %s", e)

    def on_session_end(self, messages: List[Dict[str, Any]]) -> None:
        if not self._store:
            return
        if self._auto_propose and messages:
            for prop in _extract_proposals_from_messages(messages, self._namespace, self._session_id):
                try:
                    self._store.add_proposal(**prop)
                except Exception as e:
                    logger.debug("Failed adding Mann_Memory proposal: %s", e)
        self._maybe_auto_dream("session_end")

    def on_memory_write(self, action, target, content, metadata=None):
        if not self._store or action not in {"add", "replace"}:
            return
        namespace = self._namespace
        if target == "user":
            memory_type = "preference"
        else:
            memory_type = "fact"
        try:
            self._store.add_memory(
                content, namespace=namespace, memory_type=memory_type,
                source=f"builtin_memory:{target}:{action}", source_session=self._session_id,
                confidence=0.8, importance=0.75, metadata=metadata or {},
            )
        except Exception as e:
            logger.debug("Failed mirroring built-in memory write to Mann_Memory: %s", e)

    def on_session_switch(self, new_session_id: str, *, parent_session_id: str = "", reset: bool = False, **kwargs) -> None:
        self._session_id = new_session_id or ""

    def get_tool_schemas(self) -> List[Dict[str, Any]]:
        return [
            LOCAL_MEMORY_SEARCH_SCHEMA,
            LOCAL_MEMORY_CONTEXT_SCHEMA,
            LOCAL_MEMORY_STORE_SCHEMA,
            LOCAL_MEMORY_REVIEW_SCHEMA,
            LOCAL_MEMORY_FORGET_SCHEMA,
            LOCAL_MEMORY_MANAGE_SCHEMA,
            LOCAL_MEMORY_HONCHO_SCHEMA,
            LOCAL_MEMORY_PORTABILITY_SCHEMA,
            LOCAL_MEMORY_STATUS_SCHEMA,
        ]

    def handle_tool_call(self, tool_name: str, args: Dict[str, Any], **kwargs) -> str:
        if not self._store:
            return tool_error("Mann_Memory is not initialized")
        try:
            if tool_name == "mann_memory_store":
                content = args.get("content", "")
                ns = args.get("namespace", self._namespace)
                memory_type = args.get("memory_type", "fact")
                guard = _memory_guard(content, namespace=ns, memory_type=memory_type)
                if guard["quarantine"]:
                    prop = self._store.add_proposal(
                        content, namespace=ns, proposed_type=memory_type,
                        evidence="quarantined direct store via tool", source_session=self._session_id,
                        confidence=float(args.get("confidence", 0.7)), metadata={"source": "mann_memory_store"},
                    )
                    return _json_result(quarantined=True, guard=guard, proposal=prop)
                mem = self._store.add_memory(
                    content, namespace=ns, memory_type=memory_type, source="tool",
                    source_session=self._session_id, confidence=float(args.get("confidence", 0.7)),
                    importance=float(args.get("importance", 0.6)), metadata={"guard": guard},
                )
                return _json_result(memory=mem, guard=guard, quarantined=False)
            if tool_name == "mann_memory_search":
                ns = args.get("namespace", self._namespace)
                query = args.get("query", "")
                memories = self._store.search_memories(query, namespace=ns, limit=int(args.get("limit", 8)))
                turns = self._store.search_turns(query, namespace=ns, limit=5) if args.get("include_turns") else []
                return _json_result(memories=memories, turns=turns)
            if tool_name == "mann_memory_context":
                ns = args.get("namespace", self._namespace)
                query = args.get("query", "")
                memories = self._store.search_memories(query, namespace=ns, limit=int(args.get("limit", self._context_limit)))
                context = "\n".join(f"- [{m['memory_type']}] {m['content']}" for m in memories)
                return _json_result(context=context, memories=memories)
            if tool_name == "mann_memory_review":
                action = (args.get("action") or "list").lower()
                ns = args.get("namespace", self._namespace)
                if action == "list":
                    return _json_result(proposals=self._store.list_proposals(
                        ns, status=args.get("status", "pending"), limit=int(args.get("limit", 20))
                    ))
                if action == "propose":
                    prop = self._store.add_proposal(
                        args.get("content", ""), namespace=ns,
                        proposed_type=args.get("memory_type", "fact"), evidence="manual proposal via tool",
                        source_session=self._session_id, confidence=0.6,
                    )
                    return _json_result(proposal=prop)
                if action in {"approve", "reject"}:
                    return _json_result(proposal=self._store.review_proposal(args.get("proposal_id", ""), action))
                return tool_error("unknown review action")
            if tool_name == "mann_memory_manage":
                action = (args.get("action") or "list").lower()
                ns = args.get("namespace", self._namespace)
                if action == "list":
                    memories = self._store.list_memories(
                        namespace=ns, status=args.get("status", "active"),
                        limit=int(args.get("limit", 50)), query=args.get("query", ""),
                    )
                    return _json_result(memories=memories)
                if action == "show":
                    mem = self._store.get_memory(args.get("memory_id", ""))
                    if not mem:
                        return tool_error("memory not found", memory_id=args.get("memory_id", ""))
                    return _json_result(memory=mem)
                if action == "update":
                    update_kwargs: dict[str, Any] = {}
                    for key in ("content", "memory_type", "importance", "confidence"):
                        if key in args and args.get(key) is not None:
                            update_kwargs[key] = args.get(key)
                    if not update_kwargs:
                        return tool_error("update requires content, memory_type, importance, or confidence")
                    mem = self._store.update_memory(args.get("memory_id", ""), **update_kwargs)
                    return _json_result(memory=mem)
                if action in {"archive", "delete"}:
                    mem = self._store.update_memory(
                        args.get("memory_id", ""), status="deleted" if action == "delete" else "archived"
                    )
                    return _json_result(memory=mem)
                return tool_error("unknown memory manage action")
            if tool_name == "mann_memory_forget":
                status = "deleted" if args.get("mode") == "delete" else "archived"
                mem = self._store.update_memory(args.get("memory_id", ""), status=status)
                return _json_result(memory=mem)
            if tool_name == "mann_memory_graph":
                action = (args.get("action") or "context").lower()
                ns = args.get("namespace", self._namespace)
                if action == "upsert_peer":
                    peer = self._store.upsert_peer(
                        args.get("peer_handle", args.get("peer_id", "default")), namespace=ns,
                        role=args.get("role", "user"), metadata={"source": "tool"},
                    )
                    return _json_result(peer=peer)
                if action == "upsert_session":
                    session = self._store.upsert_session(
                        args.get("session_id", self._session_id), namespace=ns,
                        title=args.get("title", ""), metadata={"source": "tool"},
                    )
                    return _json_result(session=session)
                if action == "add_message":
                    message = self._store.add_message(
                        args.get("content", ""), namespace=ns,
                        session_id=args.get("session_id", self._session_id), peer_id=args.get("peer_id", ""),
                        role=args.get("role", "user"), metadata={"source": "tool"},
                    )
                    return _json_result(message=message)
                if action == "add_conclusion":
                    conclusion = self._store.add_conclusion(
                        args.get("content", ""), namespace=ns,
                        session_id=args.get("session_id", self._session_id), peer_id=args.get("peer_id", ""),
                        scope=args.get("scope", "workspace"), confidence=float(args.get("confidence", 0.7)),
                        certainty=args.get("certainty", ""), premises=args.get("premises", []),
                        support_summary=args.get("support_summary", ""), caveats=args.get("caveats", ""),
                        supersedes=args.get("supersedes", ""), extraction_method=args.get("extraction_method", ""),
                        review_required=args.get("review_required") if "review_required" in args else None,
                        metadata={"source": "tool"},
                    )
                    return _json_result(conclusion=conclusion)
                if action == "extract_conclusions":
                    dry_run = str(args.get("dry_run", False)).lower() in {"1", "true", "yes"}
                    extraction = self._store.extract_conclusions(
                        namespace=ns,
                        session_id=args.get("session_id", ""), peer_id=args.get("peer_id", ""),
                        limit=int(args.get("limit", 24)), dry_run=dry_run,
                    )
                    return _json_result(extraction=extraction)
                if action == "build_representation":
                    representation = self._store.build_representation(
                        namespace=ns, peer_id=args.get("peer_id", ""), kind=args.get("kind", "peer_context"),
                        limit=int(args.get("limit", 12)),
                    )
                    return _json_result(representation=representation)
                if action == "dream":
                    dream = self._store.dream_cycle(
                        namespace=ns, peer_id=args.get("peer_id", ""), limit=int(args.get("limit", 24))
                    )
                    return _json_result(dream=dream)
                if action == "cleanup":
                    return _json_result(cleanup=self._store.cleanup_noise(ns))
                if action == "cleanup_hygiene":
                    dry_run = str(args.get("dry_run", True)).lower() not in {"0", "false", "no"}
                    return _json_result(cleanup=self._store.cleanup_memory_hygiene(ns, dry_run=dry_run))
                if action == "triage_review_queue":
                    dry_run = str(args.get("dry_run", True)).lower() not in {"0", "false", "no"}
                    return _json_result(triage=self._store.triage_review_queue(
                        namespace=ns, limit=int(args.get("limit", 50)), dry_run=dry_run,
                    ))
                if action == "self_maintain":
                    return _json_result(maintenance=self._store.self_maintain(
                        ns, assistant_handle=args.get("peer_handle", self._assistant_handle), limit=int(args.get("limit", self._auto_dream_limit))
                    ))
                if action == "context":
                    return _json_result(context=self._store.graph_context(
                        args.get("query", args.get("content", "")), namespace=ns, limit=int(args.get("limit", 8))
                    ))
                if action == "reason_context":
                    return _json_result(reason_context=self._store.reason_context(
                        args.get("query", args.get("content", "")), namespace=ns, limit=int(args.get("limit", 8))
                    ))
                return tool_error("unknown graph action")
            if tool_name == "mann_memory_portability":
                action = (args.get("action") or "").lower()
                ns = args.get("namespace", "")
                path = args.get("path", "")
                if action == "export_jsonl":
                    if not path:
                        return tool_error("path is required for export_jsonl")
                    return _json_result(export=self._store.export_jsonl(
                        path, namespace=ns, include_archived=args.get("include_archived", True)
                    ))
                if action == "backup_sqlite":
                    if not path:
                        return tool_error("path is required for backup_sqlite")
                    return _json_result(backup=self._store.backup_sqlite(path))
                if action == "export_backup":
                    if not path:
                        return tool_error("path is required for export_backup")
                    return _json_result(export_backup=self._store.export_backup(
                        path, namespace=ns, include_archived=args.get("include_archived", True)
                    ))
                if action == "migrations":
                    return _json_result(schema_version=_SCHEMA_VERSION, migrations=self._store.schema_migrations())
                if action == "restore_sqlite":
                    if not path:
                        return tool_error("path is required for restore_sqlite")
                    return _json_result(restore=self._store.restore_sqlite(path))
                if action == "import_jsonl":
                    if not path:
                        return tool_error("path is required for import_jsonl")
                    return _json_result(import_result=self._store.import_jsonl(
                        path,
                        namespace=ns,
                        dry_run=str(args.get("dry_run", True)).lower() not in {"0", "false", "no"},
                        overwrite=bool(args.get("overwrite", False)),
                    ))
                return tool_error("unknown portability action")
            if tool_name == "mann_memory_status":
                return _json_result(status=self._store.counts())
            return tool_error(f"Unknown Mann_Memory tool: {tool_name}")
        except Exception as e:
            return tool_error(str(e))


def register(ctx) -> None:
    ctx.register_memory_provider(LocalSQLiteMemoryProvider())
