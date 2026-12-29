"""Operator-granted namespace capabilities; tool arguments never grant access.

This is an application boundary, not a sandbox against same-UID Python/SQL.
"""
from dataclasses import dataclass, field
from types import MappingProxyType
import inspect
import re


def strict_namespace(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", value, flags=re.ASCII):
        raise ValueError("invalid namespace")
    return value


@dataclass(frozen=True)
class AccessPolicy:
    namespace: str = "default"
    allowed_namespaces: frozenset = field(default_factory=frozenset)
    trusted_admin: bool = False
    legacy_aliases: object = field(default_factory=dict)
    transfer_root: object = None
    read_only_namespaces: frozenset = field(default_factory=frozenset)

    def __post_init__(self):
        aliases = dict(self.legacy_aliases or {})
        for key, value in aliases.items():
            if not isinstance(key, str) or not key:
                raise ValueError("invalid legacy alias")
            strict_namespace(value)
        object.__setattr__(self, "legacy_aliases", MappingProxyType(aliases))
        bound = aliases.get(self.namespace, self.namespace)
        if bound not in aliases.values():
            strict_namespace(bound)
        readonly = {aliases.get(n, n) for n in self.read_only_namespaces}
        grants = {aliases.get(n, n) for n in self.allowed_namespaces} | {bound} | readonly
        object.__setattr__(self, "read_only_namespaces", frozenset(readonly))
        for ns in grants:
            if ns not in aliases.values():
                strict_namespace(ns)
        object.__setattr__(self, "namespace", bound)
        object.__setattr__(self, "allowed_namespaces", frozenset(grants))

    @property
    def default_namespace(self):
        return self.namespace

    @property
    def admin(self):
        return self.trusted_admin

    @property
    def namespaces(self):
        return self.allowed_namespaces

    @property
    def portability_root(self):
        from pathlib import Path
        return Path(self.transfer_root) if self.transfer_root is not None else None

    def authorize_namespace(self, namespace):
        return self.resolve(namespace)

    def require_write(self, namespace):
        ns = self.resolve(namespace)
        if not self.admin and ns in self.read_only_namespaces:
            raise PermissionError("namespace is read only")
        return ns

    def require_admin(self):
        if not self.trusted_admin:
            raise PermissionError("administrator access required")

    def resolve(self, value=None):
        ns = self.namespace if value is None else self.legacy_aliases.get(value, value)
        if ns not in self.legacy_aliases.values():
            strict_namespace(ns)
        if not self.trusted_admin and ns not in self.allowed_namespaces:
            raise PermissionError("namespace not authorized")
        return ns


TABLES = {"memory": "memories", "proposal": "review_queue", "peer": "peers", "session": "memory_sessions", "message": "messages", "turn": "turns", "conclusion": "conclusions", "representation": "representations"}


class AuthorizedStore:
    """Caller-bound view. Raw store remains an explicitly trusted library API."""
    def __init__(self, store, policy):
        self._target = store
        self.policy = policy

    def _check_id(self, kind, record_id, namespace=None, required=True):
        if not record_id:
            return
        table = TABLES[kind]
        with self._target._lock, self._target._connect() as conn:
            row = conn.execute(f"SELECT namespace FROM {table} WHERE id=?", (record_id,)).fetchone()
        if not row:
            if required:
                raise ValueError("referenced record not found")
            return
        ns = self.policy.resolve(row["namespace"])
        if namespace is not None and ns != namespace:
            raise PermissionError("reference namespace mismatch")
        return ns

    def counts(self):
        result = self._target.counts()
        if not self.policy.admin:
            result.pop("db_path", None)
        def scoped(value):
            if isinstance(value, list):
                return [r for r in value if self.policy.trusted_admin or r.get("namespace") in self.policy.allowed_namespaces]
            if isinstance(value, dict):
                return {k: scoped(v) for k, v in value.items()}
            return value
        return scoped(result)

    def __getattr__(self, name):
        if name.startswith("_") or name in {"db_path", "rebuild_fts"}:
            raise AttributeError(name)
        method = getattr(self._target, name)
        if not callable(method):
            raise AttributeError(name)
        def authorized(*args, **kwargs):
            from . import _legacy
            transfer = name in {"backup_sqlite", "restore_sqlite", "export_backup"}
            template = None if transfer else getattr(_legacy._Store, name, None)
            signature = inspect.signature(template) if template else inspect.signature(method)
            if template:
                signature = signature.replace(parameters=list(signature.parameters.values())[1:])
            bound = signature.bind(*args, **kwargs)
            values = bound.arguments
            if transfer:
                if "policy" in values:
                    raise PermissionError("cannot override caller policy")
                values["policy"] = self.policy
            if transfer and values.get("full") is True:
                self.policy.require_admin()
                if "namespace" in values:
                    raise ValueError("full conflicts with namespace")
            elif "namespace" in signature.parameters:
                values["namespace"] = self.policy.resolve(values.get("namespace", None))
            ns = values.get("namespace")
            restricted_shared = not self.policy.admin and ns in self.policy.read_only_namespaces
            readonly_call = name.startswith(("get_", "list_", "search_", "export_", "preview_")) or name in {"graph_context", "reason_context", "schema_migrations", "auto_dream_state", "backup_sqlite", "retention_preview"}
            readonly_call = readonly_call or (name in {"extract_conclusions", "triage_review_queue", "cleanup_memory_hygiene"} and values.get("dry_run") is True)
            if not self.policy.admin and (ns or self.policy.namespace) in self.policy.read_only_namespaces and name in {"export_jsonl", "export_backup", "import_jsonl", "preview_jsonl_import", "restore_sqlite", "backup_sqlite"}:
                raise PermissionError("shared fact grants do not authorize raw transfers")
            if ns is not None and not readonly_call:
                self.policy.require_write(ns)
            if name == "search_memories" and restricted_shared:
                values["update_usage"] = False
            if name in {"search_messages", "search_turns", "search_conclusions", "list_proposals"} and restricted_shared:
                # Shared fact grants never imply conversation or derived-graph access.
                return []
            if name in {"graph_context", "reason_context"} and restricted_shared:
                from .security import redact_public
                memories = self._target.search_memories(values.get("query", ""), ns, values.get("limit", 8), update_usage=False)
                facts = redact_public(memories, self._target)
                return {"namespace": ns, "read_only": True, "memories": facts, "what_we_know": [r["content"] for r in facts if "content" in r]}
            if values.get("session_id") and name != "upsert_session":
                values["session_id"] = self._target._resolve_session_reference(values["session_id"], ns or self.policy.namespace)
            for kind in TABLES:
                key = kind + "_id"
                if key in values:
                    # Session creation may introduce a new external session key.
                    if name == "upsert_session" and kind == "session":
                        continue
                    owner = self._check_id(kind, values[key], ns, required=kind != "session")
                    if owner and not readonly_call:
                        self.policy.require_write(owner)
            metadata = values.get("metadata") or {}
            premises = values.get("premises") or metadata.get("premises", [])
            if isinstance(premises, str):
                import json
                premises = json.loads(premises)
            for premise in premises:
                kind = premise.get("type")
                if kind not in TABLES:
                    raise ValueError("unsupported evidence type")
                self._check_id(kind, premise.get("id"), ns)
            supersedes = values.get("supersedes") or metadata.get("supersedes")
            if supersedes:
                self._check_id("conclusion", supersedes, ns)
            result = method(*bound.args, **bound.kwargs)
            from .security import redact_public
            return redact_public(result, self._target, admin=self.policy.admin)
        return authorized
