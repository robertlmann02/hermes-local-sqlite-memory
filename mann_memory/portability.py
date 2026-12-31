"""Bounded, transactional, namespace-scoped portable storage transfers.

No deserialized schema or SQL is executed. SQLite imports are converted into
allowlisted logical rows; only explicit administrator physical backups copy pages.
"""
from __future__ import annotations

from contextlib import closing, contextmanager, nullcontext
from contextvars import ContextVar
from functools import lru_cache, wraps
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import tempfile
from types import SimpleNamespace
import uuid
from typing import Any

TABLES = ("memories", "turns", "review_queue", "workspaces", "peers", "memory_sessions", "messages", "conclusions", "representations")
MAX_BYTES = 128 * 1024 * 1024
MAX_LINE = 1024 * 1024
MAX_ROWS = 200000
TYPE_TABLE = {"memory": "memories", "turn": "turns", "proposal": "review_queue", "session": "memory_sessions", "peer": "peers", "message": "messages", "conclusion": "conclusions"}
PROTECTED = {"provenance", "verified_user", "verified", "trusted", "author_verified", "author_id", "turn_author", "owner_attested", "verified_by", "guard", "runtime_sync"}


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def _namespace(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", value):
        raise ValueError("invalid namespace")
    return value


def _loads(value) -> Any:
    def pairs(items):
        result = {}
        for key, item in items:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = item
        return result
    return json.loads(value, object_pairs_hook=pairs, parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite JSON")))


def _guard_metadata(value, depth=0):
    if depth > 32:
        raise ValueError("metadata nesting limit")
    if isinstance(value, dict):
        for name, child in value.items():
            if not isinstance(child, (dict, list)):
                yield f"{name}: {child}"
            yield from _guard_metadata(child, depth + 1)
    elif isinstance(value, list):
        for child in value:
            yield from _guard_metadata(child, depth + 1)


def _untrust(value, depth=0) -> Any:
    if depth > 32:
        raise ValueError("metadata nesting limit")
    if isinstance(value, dict):
        return {k: _untrust(v, depth + 1) for k, v in value.items() if k not in PROTECTED}
    if isinstance(value, list):
        return [_untrust(v, depth + 1) for v in value]
    return value


_POLICY_CONTEXT: ContextVar[Any] = ContextVar("mann_memory_transfer_policy", default=None)


def _with_policy(method):
    @wraps(method)
    def bound(self, *args, **kwargs):
        context = _POLICY_CONTEXT.get()
        if kwargs.get("policy") is not None:
            policy = kwargs["policy"]
        elif context is not None and context[0] is self:
            policy = context[1]
        else:
            policy = self._portability_policy()
        token = _POLICY_CONTEXT.set((self, policy))
        try:
            return method(self, *args, **kwargs)
        finally:
            _POLICY_CONTEXT.reset(token)
    return bound


class PortabilityMixin:
    # Native storage protocol supplied by the final MRO.
    db_path: Path
    _lock: Any
    _connect: Any
    _table_columns: Any
    _rebuild_fts_locked: Any
    _all_table_counts: Any

    def _portability_policy(self):
        context = _POLICY_CONTEXT.get()
        return context[1] if context is not None and context[0] is self else getattr(self, "_access_policy", None)

    def _transfer_scope(self, namespace=""):
        policy = self._portability_policy()
        if policy is None:
            return _namespace(namespace) if namespace else ""
        if policy.admin:
            return policy.authorize_namespace(namespace) if namespace else ""
        value = policy.authorize_namespace(namespace or policy.default_namespace)
        _namespace(value)
        if value in getattr(policy, "read_only_namespaces", ()):
            raise PermissionError("shared fact grants do not authorize raw transfers")
        return value

    def _transfer_admin(self):
        policy = self._portability_policy()
        return policy is None or policy.admin

    def _archive_scope(self, namespace, full):
        if type(full) is not bool or not isinstance(namespace, str):
            raise ValueError("invalid archive scope")
        if full:
            if namespace or not self._transfer_admin():
                raise PermissionError("full archive requires administrator and no namespace")
            return ""
        return self._transfer_scope(namespace)

    @contextmanager
    def _transfer_parent(self, value, create=False):
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = Path.cwd() / path
        if ".." in path.parts or not path.name:
            raise ValueError("unsafe transfer path")
        policy = self._portability_policy()
        if policy is not None and not policy.admin:
            if policy.portability_root is None:
                raise PermissionError("protected transfer root is not configured")
            root = Path(policy.portability_root).absolute()
            try:
                path.relative_to(root)
            except ValueError:
                raise PermissionError("transfer outside protected root") from None
        # Walk via directory FDs, never resolve/follow a symlink, including ancestors.
        fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            for component in path.parent.parts[1:]:
                try:
                    child = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
                except FileNotFoundError:
                    if not create:
                        raise ValueError("transfer path unavailable") from None
                    os.mkdir(component, mode=0o700, dir_fd=fd)
                    child = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
                os.close(fd)
                fd = child
            st = os.fstat(fd)
            if st.st_uid != os.getuid() or st.st_mode & 0o022:
                raise PermissionError("transfer parent must be private and owned")
            yield path, fd
        except PermissionError:
            raise
        except OSError:
            raise ValueError("unsafe or unavailable transfer path") from None
        finally:
            os.close(fd)

    @contextmanager
    def _transfer_file(self, value, output=False):
        with self._transfer_parent(value, create=output) as (path, parent):
            flags = os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK | (os.O_RDWR | os.O_CREAT | os.O_EXCL if output else os.O_RDONLY)
            if not output:
                for suffix in ("-wal", "-shm", "-journal"):
                    try:
                        os.stat(path.name + suffix, dir_fd=parent, follow_symlinks=False)
                    except FileNotFoundError:
                        continue
                    raise ValueError("input has SQLite sidecars; supply a checkpointed archive")
            try:
                candidate = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
            except FileNotFoundError:
                candidate = None
            dbst = Path(self.db_path).stat()
            if candidate and (candidate.st_dev, candidate.st_ino) == (dbst.st_dev, dbst.st_ino):
                raise ValueError("database is not a transfer file")
            fd = os.open(path.name, flags, 0o600, dir_fd=parent)
            try:
                st = os.fstat(fd)
                if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_uid != os.getuid():
                    raise ValueError("unsafe transfer file")
                dbst = Path(self.db_path).stat()
                if (st.st_dev, st.st_ino) == (dbst.st_dev, dbst.st_ino):
                    raise ValueError("database is not a transfer file")
                if not output and st.st_size > MAX_BYTES:
                    raise ValueError("transfer exceeds resource limit")
                if output:
                    os.fchmod(fd, 0o600)
                yield fd, None, path
                if output:
                    if os.fstat(fd).st_size > MAX_BYTES:
                        raise ValueError("transfer exceeds resource limit")
                    os.fsync(fd)
                    os.fsync(parent)
            except Exception:
                if output:
                    os.unlink(path.name, dir_fd=parent)
                raise
            finally:
                os.close(fd)

    def _export_header(self, namespace, include_archived):
        from . import __version__
        from ._legacy import _now
        header = {"exported_at": _now(), "record_type": "manifest", "format": "mann_memory_jsonl", "format_version": 2, "schema_version": 1, "package_version": __version__, "namespace": namespace or None, "include_archived": bool(include_archived), "unsafe_rows_excluded": not self._transfer_admin(), "tables": list(TABLES)}
        if not include_archived:
            header["retirement_filtered"] = True
        return header

    @staticmethod
    def _check_filtered_history(manifest, counts):
        # Compatibility signal, not authorization: all normal validation still
        # applies. A legacy filtered conversation has lost its suppression data.
        if (manifest.get("include_archived") is False and manifest.get("retirement_filtered") is not True
                and any(counts[name] for name in ("messages", "turns", "representations"))):
            raise ValueError("legacy active-only conversations require re-export with retirement filtering")

    def _export_filter(self, conn, namespace, include_archived):
        if include_archived:
            if self._transfer_admin():
                return None
            # A scoped history may omit a protected retirement owner. In that
            # case apply source suppression to live rows and their dependents:
            # dropping a dependency can itself remove another tombstone. Never
            # reuse the preliminary cache after narrowing the export.
            cache = {}
            scanned = 0
            for table in ('memories', 'conclusions'):
                for row in conn.execute(f"SELECT * FROM {table} WHERE namespace=? AND status!='active'", (namespace,)):
                    scanned += 1
                    if scanned > MAX_ROWS:
                        raise ValueError('transfer exceeds resource limit')
                    if not self._export_row_safe(conn, table, row, namespace, True, cache):
                        return self._active_filter(conn)
            return None
        return self._active_filter(conn)

    @staticmethod
    def _active_filter(conn):
        # Borrow the source transaction. A second connection would both contend
        # with our writer and risk observing a different retirement history.
        from .retirement import Retirement, _refresh
        source = SimpleNamespace(_lock=nullcontext(), _connect=lambda: nullcontext(conn))

        @lru_cache(maxsize=32)
        def index(namespace):
            retired = Retirement(source, namespace)
            if retired.incomplete:
                raise ValueError("incomplete retirement index")
            _refresh(conn)
            return retired

        kinds = {table: kind for kind, table in TYPE_TABLE.items()}

        def blocked(table, row):
            retired = index(row["namespace"])
            if table in ('memories', 'conclusions') and row['status'] != 'active':
                # History owners match their own text. Still check their guard
                # and recursively enforce every reference in _export_row_safe.
                return False
            if table == 'memories':
                return ('memory', row['id']) in retired or retired.memory_blocked(row)
            if table == "representations":
                # Older summaries may not record every contributing premise.
                return bool(conn.execute("SELECT 1 FROM retirement_keys WHERE namespace=? LIMIT 1", (row["namespace"],)).fetchone())
            return table in kinds and retired.blocked(kinds[table], row)

        return blocked

    def _export_row_safe(self, conn, table, row, namespace, include_archived, cache, visiting=None, depth=0, blocked=None):
        if self._transfer_admin() and blocked is None:
            return True
        row = dict(row)
        if sum(len(v) for v in row.values() if isinstance(v, str)) > MAX_LINE:
            return False
        key = (table, row["id"])
        if key in cache:
            return cache[key]
        if len(cache) >= MAX_ROWS:
            raise ValueError("transfer exceeds reference resource limit")
        if blocked is not None and blocked(table, row):
            cache[key] = False
            return False
        if depth > 32 or row.get("namespace") != namespace or row.get("status") == "quarantined":
            return False
        visiting = set() if visiting is None else visiting
        if key in visiting:
            return False
        try:
            meta = _loads(row.get("metadata") or "{}")
            if not isinstance(meta, dict):
                return False
            previous_guard = meta.get("guard")
            if isinstance(previous_guard, dict) and (previous_guard.get("quarantine") or "possible_secret" in previous_guard.get("reasons", [])):
                return False
            from .security import memory_guard
            texts = [str(value) for value in row.values() if value is not None]
            texts.extend(_guard_metadata(meta))
            if memory_guard("\n".join(texts), namespace=namespace, memory_type=row.get("memory_type", "fact")).get("quarantine"):
                cache[key] = False
                return False
            visiting.add(key)
            scalar = {"memory_id": "memories", "proposal_id": "review_queue", "message_id": "messages", "peer_id": "peers", "session_id": "memory_sessions", "conclusion_id": "conclusions", "assistant_peer_id": "peers", "kept_id": "memories"}
            arrays = {"message_ids": "messages", "memory_ids": "memories", "conclusion_ids": "conclusions", "proposal_ids": "review_queue", "peer_ids": "peers", "session_ids": "memory_sessions", "turn_ids": "turns"}
            refs = []
            if table == 'messages' and meta.get('turn_id'):
                refs.append(('turns', meta['turn_id'], True))
            def metadata_refs(value, level=0):
                if level > 32:
                    raise ValueError("metadata nesting limit")
                if isinstance(value, dict):
                    for name, child in value.items():
                        if name in scalar and child:
                            refs.append((scalar[name], child, False))
                        if name in arrays:
                            if not isinstance(child, list):
                                raise ValueError("invalid references")
                            refs.extend((arrays[name], ident, False) for ident in child)
                        if name == "supersedes" and child:
                            refs.append(("conclusions", child, False))
                        if name == "premises":
                            if not isinstance(child, list):
                                raise ValueError("invalid premises")
                            for premise in child:
                                if not isinstance(premise, dict) or premise.get("type") not in TYPE_TABLE:
                                    raise ValueError("invalid premises")
                                refs.append((TYPE_TABLE[premise["type"]], premise.get("id"), True))
                        metadata_refs(child, level + 1)
                elif isinstance(value, list):
                    for child in value:
                        metadata_refs(child, level + 1)
            metadata_refs(meta)
            if row.get("peer_id"):
                refs.append(("peers", row["peer_id"], False))
            if row.get("session_id") and table in ("messages", "conclusions"):
                refs.append(("memory_sessions", row["session_id"], False))
            for label in (row.get("source_session"), row.get("session_id") if table == "turns" else None):
                if label and conn.execute("SELECT 1 FROM memory_sessions WHERE id=?", (label,)).fetchone():
                    refs.append(("memory_sessions", label, False))
            for target_table, ident, eligible in refs:
                if not isinstance(ident, str):
                    return False
                target = conn.execute(f"SELECT * FROM {target_table} WHERE id=?", (ident,)).fetchone()
                if not target:
                    return False
                if not include_archived and target_table in ("memories", "conclusions") and target["status"] != "active":
                    return False
                if eligible and "status" in target.keys() and target["status"] in ("quarantined", "deleted", "archived", "superseded", "rejected"):
                    return False
                if not self._export_row_safe(conn, target_table, target, namespace, include_archived, cache, visiting, depth + 1, blocked):
                    return False
            cache[key] = True
            return True
        except (ValueError, TypeError, RecursionError):
            return False
        finally:
            visiting.discard(key)

    def _write_jsonl(self, conn, fh, namespace, include_archived):
        header = self._export_header(namespace, include_archived)
        encoded_header = (_json(header) + "\n").encode()
        fh.write(encoded_header)
        total_bytes = len(encoded_header)
        digest = hashlib.sha256()
        counts, excluded, scanned, cache = {}, 0, 0, {}
        blocked = self._export_filter(conn, namespace, include_archived)
        for table in TABLES:
            where, params = [], []
            if namespace:
                where.append("namespace=?")
                params.append(namespace)
            if not include_archived and table in ("memories", "conclusions"):
                where.append("status='active'")
            sql = f"SELECT * FROM {table}" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY id"
            counts[table] = 0
            for row in conn.execute(sql, params):
                scanned += 1
                if scanned > MAX_ROWS:
                    raise ValueError("transfer exceeds resource limit")
                if not self._export_row_safe(conn, table, row, namespace or row["namespace"], include_archived, cache, blocked=blocked):
                    excluded += 1
                    continue
                data = (_json({"record_type": "row", "table": table, "row": dict(row)}) + "\n").encode()
                total_bytes += len(data)
                if len(data) > MAX_LINE or total_bytes > MAX_BYTES - MAX_LINE or sum(counts.values()) >= MAX_ROWS:
                    raise ValueError("transfer exceeds resource limit")
                digest.update(data)
                fh.write(data)
                counts[table] += 1
        footer = {"record_type": "checksum", "sha256": digest.hexdigest(), "table_counts": counts, "records": sum(counts.values())}
        fh.write((_json(footer) + "\n").encode())
        return {"records": sum(counts.values()), "table_counts": counts, "excluded_rows": excluded, "schema_version": 1, "sha256": digest.hexdigest()}

    @_with_policy
    def export_jsonl(self, output_path, namespace="", include_archived=True, *, policy=None):
        namespace = self._transfer_scope(namespace)
        with self._lock, self._connect() as conn, self._transfer_file(output_path, output=True) as (fd, _, path):
            with os.fdopen(os.dup(fd), "wb") as fh:
                result = self._write_jsonl(conn, fh, namespace, include_archived)
            os.lseek(fd, 0, os.SEEK_SET)
            with os.fdopen(os.dup(fd), "rb") as fh:
                self._rehearse_export(namespace, stream=fh)
        from ._legacy import _now
        return {"path": str(path), "exported_at": _now(), **result}

    def _sanitize_import_row(self, table, row):
        meta = row.get("metadata", "{}")
        if not isinstance(meta, str):
            raise ValueError("invalid metadata")
        try:
            meta = _loads(meta)
        except (ValueError, TypeError):
            raise ValueError("invalid metadata") from None
        if not isinstance(meta, dict):
            raise ValueError("invalid metadata")
        meta = _untrust(meta)
        meta["provenance"] = {"origin": "imported", "verified_user": False}
        if table in ("conclusions", "representations"):
            meta["review_required"] = True
        # Security is mandatory: a broken guard import must abort the transfer.
        from .security import memory_guard
        texts = [row.get(key, "") or "" for key in ("content", "user_content", "assistant_content", "evidence", "title", "handle", "role", "source")]
        texts.append(_json(meta))
        texts.extend(_guard_metadata(meta))
        guard = memory_guard("\n".join(texts), namespace=row["namespace"], memory_type=row.get("memory_type", "fact"))
        if guard.get("quarantine") and row.get("status") != "quarantined":
            raise ValueError("unsafe imported content")
        if row.get("status") == "quarantined" and table != "review_queue":
            raise ValueError("invalid quarantined row")
        meta["guard"] = guard
        row["metadata"] = _json(meta)
        validator = getattr(self, "_validate_import_row", None)
        if validator:
            validator(table, row)
        return row

    def _stage_jsonl(self, fh, stage, conn, namespace):
        digest, counts = hashlib.sha256(), {t: 0 for t in TABLES}
        manifest, footer = None, None
        total, seen = 0, 0
        while True:
            line = fh.readline(MAX_LINE + 1)
            if not line:
                break
            total += len(line)
            if len(line) > MAX_LINE or total > MAX_BYTES:
                raise ValueError("transfer exceeds resource limit")
            if not line.strip():
                continue
            try:
                rec = _loads(line)
            except (ValueError, UnicodeError, RecursionError):
                raise ValueError("invalid JSONL transfer") from None
            if not isinstance(rec, dict):
                raise ValueError("invalid JSONL record")
            kind = rec.get("record_type")
            if manifest is None:
                if kind != "manifest" or rec.get("format") != "mann_memory_jsonl" or rec.get("schema_version") != 1 or rec.get("format_version") not in (1, 2):
                    raise ValueError("unsupported transfer manifest")
                if rec.get("tables") != list(TABLES):
                    raise ValueError("invalid table manifest")
                manifest = rec
                continue
            if footer is not None:
                raise ValueError("records after checksum")
            if kind == "checksum":
                footer = rec
                continue
            if kind != "row" or set(rec) != {"record_type", "table", "row"}:
                raise ValueError("invalid transfer record")
            table, row = rec["table"], rec["row"]
            if table not in TABLES or not isinstance(row, dict):
                raise ValueError("unsupported transfer table")
            columns = self._table_columns(conn, table)
            if set(row) != columns or not row.get("id") or not isinstance(row["id"], str) or len(row["id"]) > 160:
                raise ValueError("invalid row columns or identifier")
            if any(isinstance(v, (dict, list)) for v in row.values()):
                raise ValueError("invalid row values")
            for col in conn.execute(f"PRAGMA table_info({table})"):
                name, typ, required = col[1], col[2], col[3]
                val = row[name]
                if val is None:
                    if required or name == "id":
                        raise ValueError("missing required value")
                elif typ == "TEXT" and not isinstance(val, str):
                    raise ValueError("invalid text value")
                elif typ in ("INTEGER", "REAL") and (type(val) not in (int, float) or not math.isfinite(val)):
                    raise ValueError("invalid numeric value")
            ns = _namespace(row.get("namespace"))
            if namespace and ns != namespace:
                raise PermissionError("transfer namespace mismatch")
            self._transfer_scope(ns)
            if manifest.get("namespace") and manifest["namespace"] != ns:
                raise ValueError("manifest namespace mismatch")
            digest.update(line)
            row = self._sanitize_import_row(table, dict(row))
            try:
                stage.execute("INSERT INTO rows VALUES(?,?,?,?)", (table, row["id"], ns, _json(row)))
            except sqlite3.IntegrityError:
                raise ValueError("duplicate transfer identifier") from None
            seen += 1
            counts[table] += 1
            if seen > MAX_ROWS:
                raise ValueError("transfer exceeds resource limit")
        if manifest is None:
            raise ValueError("missing transfer manifest")
        if manifest["format_version"] == 2:
            if footer is None or footer.get("sha256") != digest.hexdigest() or footer.get("table_counts") != counts or footer.get("records") != seen:
                raise ValueError("transfer checksum mismatch")
        self._check_filtered_history(manifest, counts)
        return counts

    def _validate_references(self, stage, conn, overwrite=True, replacement=False, scope=""):
        def target(table, ident, namespace, eligible=True):
            if not isinstance(ident, str) or not ident or len(ident) > 160:
                raise ValueError("invalid reference")
            row = stage.execute("SELECT payload FROM rows WHERE table_name=? AND id=?", (table, ident)).fetchone()
            value = json.loads(row[0]) if row else None
            if not overwrite:
                existing = conn.execute(f"SELECT * FROM {table} WHERE id=?", (ident,)).fetchone()
                if existing:
                    value = dict(existing)
            if value is None:
                row = conn.execute(f"SELECT * FROM {table} WHERE id=?", (ident,)).fetchone()
                value = dict(row) if row else None
                if value and replacement and (not scope or value["namespace"] == scope):
                    raise ValueError("restore would remove a referenced record")
            if not value or value["namespace"] != namespace:
                raise ValueError("missing or cross-namespace reference")
            if value.get("status") in (("quarantined", "deleted", "archived", "superseded", "rejected") if eligible else ("quarantined", "deleted", "rejected")):
                raise ValueError("ineligible reference")
            return value
        for table, payload in stage.execute("SELECT table_name,payload FROM rows ORDER BY table_name,id"):
            row = json.loads(payload)
            namespace = row["namespace"]
            meta = json.loads(row.get("metadata", "{}"))
            # Source/session strings on turns and memories are historical external
            # session labels, not graph IDs. Graph session/peer fields are strict.
            if table in ("messages", "conclusions") and row.get("session_id"):
                target("memory_sessions", row["session_id"], namespace)
            if row.get("peer_id"):
                target("peers", row["peer_id"], namespace)
            if table == 'messages' and 'turn_id' in meta:
                turn = target('turns', meta['turn_id'], namespace)
                if (row['role'] not in ('user', 'assistant') or turn['session_id'] != row['session_id']
                        or turn[row['role'] + '_content'] != row['content']):
                    raise ValueError('invalid synchronized turn reference')
            for key in ("session_id", "source_session"):
                label = row.get(key)
                if label and (stage.execute("SELECT 1 FROM rows WHERE table_name='memory_sessions' AND id=?", (label,)).fetchone() or conn.execute("SELECT 1 FROM memory_sessions WHERE id=?", (label,)).fetchone()):
                    target("memory_sessions", label, namespace)
            premises = meta.get("premises", [])
            if not isinstance(premises, list) or len(premises) > 1000:
                raise ValueError("invalid premises")
            historical = False
            for premise in premises:
                if not isinstance(premise, dict) or premise.get("type") not in TYPE_TABLE:
                    raise ValueError("invalid premise")
                # A retired premise can document a historical conclusion, never
                # justify an active one. Only accept co-transferred evidence;
                # quarantine, deletion, rejection and quote checks still apply.
                kind = TYPE_TABLE[premise["type"]]
                ident = premise.get("id")
                history = self._transfer_admin() and table == "conclusions" and kind in ("memories", "conclusions")
                evidence = target(kind, ident, namespace, eligible=not history)
                if evidence.get("status") in ("archived", "superseded"):
                    archived = stage.execute("SELECT payload FROM rows WHERE table_name=? AND id=?", (kind, ident)).fetchone()
                    if not archived or json.loads(archived[0])["status"] != evidence["status"]:
                        raise ValueError("ineligible reference")
                    historical = True
                quote = premise.get("quote")
                text = "\n".join(str(evidence.get(k, "") or "") for k in ("content", "user_content", "assistant_content", "evidence"))
                if "quote" in premise and (not isinstance(quote, str) or quote not in text):
                    raise ValueError("invalid evidence quote")
            if historical and row.get("status") == "active":
                row["status"] = "archived"
                meta["recall_blocked"] = True
                row["metadata"] = _json(meta)
                stage.execute("UPDATE rows SET payload=? WHERE table_name=? AND id=?", (_json(row), table, row["id"]))
            if meta.get("supersedes"):
                if table == "conclusions" and meta["supersedes"] == row["id"]:
                    raise ValueError("self supersession")
                target("conclusions", meta["supersedes"], namespace, eligible=False)
            scalar_refs = {"memory_id": "memories", "proposal_id": "review_queue", "message_id": "messages", "peer_id": "peers", "session_id": "memory_sessions", "conclusion_id": "conclusions", "assistant_peer_id": "peers", "kept_id": "memories"}
            def scan(value, depth=0):
                if depth > 32:
                    raise ValueError("metadata nesting limit")
                if isinstance(value, dict):
                    for key, child in value.items():
                        if key in scalar_refs and child:
                            target(scalar_refs[key], child, namespace)
                        array_refs = {"message_ids": "messages", "memory_ids": "memories", "conclusion_ids": "conclusions", "proposal_ids": "review_queue", "peer_ids": "peers", "session_ids": "memory_sessions", "turn_ids": "turns"}
                        if key in array_refs:
                            if not isinstance(child, list) or len(child) > MAX_ROWS:
                                raise ValueError("invalid nested references")
                            for ident in child:
                                target(array_refs[key], ident, namespace)
                        if key == "premises" and value is not meta:
                            if not isinstance(child, list):
                                raise ValueError("invalid nested premises")
                            for premise in child:
                                if not isinstance(premise, dict) or premise.get("type") not in TYPE_TABLE:
                                    raise ValueError("invalid nested premise")
                                evidence = target(TYPE_TABLE[premise["type"]], premise.get("id"), namespace)
                                quote = premise.get("quote")
                                text = "\n".join(str(evidence.get(k, "") or "") for k in ("content", "user_content", "assistant_content", "evidence"))
                                if quote and (not isinstance(quote, str) or quote not in text):
                                    raise ValueError("invalid nested evidence quote")
                        if key == "supersedes" and child and value is not meta:
                            target("conclusions", child, namespace, eligible=False)
                        scan(child, depth + 1)
                elif isinstance(value, list):
                    for child in value:
                        scan(child, depth + 1)
            scan(meta)
            for key, typ in (("message_ids", "messages"), ("memory_ids", "memories"), ("conclusion_ids", "conclusions")):
                refs = meta.get(key, [])
                if not isinstance(refs, list) or len(refs) > MAX_ROWS:
                    raise ValueError("invalid references")
                for ident in refs:
                    target(typ, ident, namespace)

    def _rebuild_transfer_fts(self, conn, namespace):
        if not namespace:
            self._rebuild_fts_locked(conn)
            return
        statements = {
            "memories_fts": "INSERT INTO memories_fts(id,namespace,memory_type,content,source) SELECT id,namespace,memory_type,content,COALESCE(source,'') FROM memories WHERE status='active' AND namespace=?",
            "turns_fts": "INSERT INTO turns_fts(id,namespace,session_id,content) SELECT id,namespace,COALESCE(session_id,''),'User: '||COALESCE(user_content,'')||char(10)||'Assistant: '||COALESCE(assistant_content,'') FROM turns WHERE namespace=?",
            "messages_fts": "INSERT INTO messages_fts(id,namespace,session_id,peer_id,role,content) SELECT id,namespace,COALESCE(session_id,''),COALESCE(peer_id,''),role,content FROM messages WHERE namespace=?",
            "conclusions_fts": "INSERT INTO conclusions_fts(id,namespace,session_id,peer_id,scope,content) SELECT id,namespace,COALESCE(session_id,''),COALESCE(peer_id,''),scope,content FROM conclusions WHERE status='active' AND namespace=?",
        }
        for table, statement in statements.items():
            conn.execute(f"DELETE FROM {table} WHERE namespace=?", (namespace,))
            conn.execute(statement, (namespace,))
        if not self._transfer_admin():
            cache = {}
            for primary in ("memories", "turns", "messages", "conclusions"):
                for row in conn.execute(f"SELECT * FROM {primary} WHERE namespace=?", (namespace,)):
                    if not self._export_row_safe(conn, primary, row, namespace, True, cache):
                        conn.execute(f"DELETE FROM {primary}_fts WHERE namespace=? AND id=?", (namespace, row["id"]))

    def _apply_stage(self, stage, conn, overwrite, dry_run, replacement=False):
        stats = {"seen": 0, "insertable": 0, "duplicates": 0, "conflicts": 0, "inserted": 0, "overwritten": 0, "skipped": 0}
        # Validate global primary keys before overwrite: OR REPLACE is forbidden,
        # as it could delete a foreign row via a secondary UNIQUE constraint.
        for table, ident, ns, payload in stage.execute("SELECT * FROM rows ORDER BY table_name,id"):
            row = json.loads(payload)
            stats["seen"] += 1
            current = conn.execute(f"SELECT * FROM {table} WHERE id=?", (ident,)).fetchone()
            if current and current["namespace"] != ns:
                raise PermissionError("cross-namespace identifier collision")
            if current:
                if not self._transfer_admin() and not self._export_row_safe(conn, table, current, ns, True, {}):
                    raise ValueError("import cannot overwrite a protected row")
                if current.keys() and "status" in current.keys() and current["status"] == "quarantined" and row.get("status") != "quarantined":
                    raise ValueError("import cannot release quarantine")
                stats["duplicates"] += 1
                # Provenance is deliberately reset on import, not a content
                # conflict by itself. Report meaningful existing-row changes.
                previous = dict(current)
                incoming = dict(row)
                previous["metadata"] = _untrust(_loads(previous.get("metadata") or "{}"))
                incoming["metadata"] = _untrust(_loads(incoming.get("metadata") or "{}"))
                if previous != incoming:
                    stats["conflicts"] += 1
                if not overwrite:
                    stats["skipped"] += 1
                    continue
            secondary = []
            if table == "workspaces":
                secondary = ["namespace"]
            elif table == "peers":
                secondary = ["namespace", "handle"]
            elif table == "representations":
                secondary = ["namespace", "peer_id", "kind"]
            if secondary:
                query = " AND ".join(f'"{c}" IS ?' for c in secondary)
                collision = conn.execute(f"SELECT id FROM {table} WHERE {query}", [row.get(c) for c in secondary]).fetchone()
                if collision and collision[0] != ident:
                    if not replacement:
                        raise ValueError("secondary unique conflict")
                    other = conn.execute(f"SELECT * FROM {table} WHERE id=?", (collision[0],)).fetchone()
                    if not self._transfer_admin() and not self._export_row_safe(conn, table, other, ns, True, {}):
                        raise ValueError("restore cannot replace a protected row")
            stats["insertable"] += 1
            if dry_run:
                continue
            columns = list(row)
            if current:
                updates = [c for c in columns if c != "id"]
                conn.execute(f"UPDATE {table} SET " + ",".join(f'"{c}"=?' for c in updates) + " WHERE id=? AND namespace=?", [row[c] for c in updates] + [ident, ns])
                stats["overwritten"] += 1
            else:
                conn.execute(f"INSERT INTO {table}(" + ",".join(f'"{c}"' for c in columns) + ") VALUES (" + ",".join("?" for _ in columns) + ")", [row[c] for c in columns])
                stats["inserted"] += 1
        return stats

    def _preview_stage(self, stage, conn, overwrite, replacement=False):
        """Describe at most twenty validated candidates, without leaking quarantine."""
        from .security import row_guard
        previews = []
        for table, ident, namespace, payload in stage.execute("SELECT * FROM rows ORDER BY table_name,id LIMIT 20"):
            row = json.loads(payload)
            exists = conn.execute(f"SELECT 1 FROM {table} WHERE id=?", (ident,)).fetchone()
            action = ("replace" if replacement else "overwrite" if overwrite else "skip_duplicate") if exists else "insert"
            item = {"table": table, "id": ident, "namespace": namespace, "action": action, "status": row.get("status", "active")}
            if not self._transfer_admin() and (row.get("status") == "quarantined" or row_guard(row).get("quarantine")):
                item["redacted"] = True
            else:
                item["content"] = str(row.get("content") or row.get("title") or row.get("handle") or row.get("user_content") or "")[:240]
            previews.append(item)
        return previews

    def _verify_bundle_member(self, input_path, kind):
        path = Path(input_path)
        manifest_path = path.parent / "manifest.json"
        if path.name not in ("memory.jsonl", "memory.sqlite3"):
            return
        try:
            with self._transfer_file(manifest_path) as (fd, _, _):
                raw = os.read(fd, MAX_LINE + 1)
        except FileNotFoundError:
            return
        except ValueError:
            # A missing standalone manifest is allowed, but malformed/symlinked
            # manifests must never silently disable verification.
            with self._transfer_parent(manifest_path) as (_, parent):
                try:
                    os.stat(manifest_path.name, dir_fd=parent, follow_symlinks=False)
                except FileNotFoundError:
                    return
            raise
        if len(raw) > MAX_LINE:
            raise ValueError("bundle manifest exceeds resource limit")
        manifest = _loads(raw)
        if not isinstance(manifest, dict) or manifest.get("format") != "mann_memory_export_backup" or manifest.get("format_version") != 2 or manifest.get("schema_version") != 1:
            raise ValueError("invalid bundle manifest")
        namespace = self._transfer_scope(manifest.get("namespace") or "")
        if not self._transfer_admin() and manifest.get("namespace") != namespace:
            raise PermissionError("bundle namespace mismatch")
        files = manifest.get("files")
        if not isinstance(files, dict) or set(files) != {"jsonl", "sqlite"}:
            raise ValueError("invalid bundle file manifest")
        for typ, filename in (("jsonl", "memory.jsonl"), ("sqlite", "memory.sqlite3")):
            info = files[typ]
            if not isinstance(info, dict) or info.get("path") != filename:
                raise ValueError("invalid bundle member path")
            with self._transfer_file(path.parent / filename) as (fd, _, _), os.fdopen(os.dup(fd), "rb") as fh:
                size = os.fstat(fd).st_size
                digest = hashlib.file_digest(fh, "sha256").hexdigest()
            if info.get("bytes") != size or info.get("sha256") != digest:
                raise ValueError("bundle checksum mismatch")
        return manifest

    @_with_policy
    def preview_jsonl_import(self, input_path, namespace="", *, policy=None):
        return self.import_jsonl(input_path, namespace, dry_run=True)

    @_with_policy
    def import_jsonl(self, input_path, namespace="", dry_run=True, overwrite=False, *, policy=None):
        self._verify_bundle_member(input_path, "jsonl")
        return self._import_jsonl(input_path, namespace, dry_run, overwrite)

    def _import_jsonl(self, input_path, namespace="", dry_run=True, overwrite=False, *, replacement=False, before=None, allow_full=False):
        if type(dry_run) is not bool or type(overwrite) is not bool:
            raise ValueError("dry_run and overwrite must be booleans")
        namespace = self._transfer_scope(namespace)
        preserved_protected_rows = 0
        impact = {}
        with self._lock, tempfile.TemporaryDirectory(prefix="mann-transfer-") as temp:
            stage_path = Path(temp) / "stage.sqlite3"
            stage = sqlite3.connect(str(stage_path))
            os.chmod(stage_path, 0o600)
            stage.execute("PRAGMA cache_size=-2048")
            stage.execute("PRAGMA temp_store=FILE")
            stage.execute(f"PRAGMA max_page_count={(MAX_BYTES * 2) // 4096}")
            try:
                stage.execute("CREATE TABLE rows(table_name TEXT,id TEXT,namespace TEXT,payload TEXT,PRIMARY KEY(table_name,id))")
                with self._connect() as conn, self._transfer_file(input_path) as (fd, _, path), os.fdopen(os.dup(fd), "rb") as fh:
                    conn.execute("ROLLBACK")
                    conn.execute("BEGIN IMMEDIATE")
                    counts = self._stage_jsonl(fh, stage, conn, namespace)
                    self._validate_references(stage, conn, overwrite, replacement, namespace)
                    previews = self._preview_stage(stage, conn, overwrite, replacement)
                    if replacement:
                        self._check_removed_references(stage, conn, namespace)
                        impact = self._replacement_impact(stage, conn, namespace)
                        if not namespace and not allow_full and not self._empty_destination(conn):
                            raise PermissionError("full replacement requires explicit authorization")
                        if not self._transfer_admin():
                            selected = sum(conn.execute(f"SELECT count(*) FROM {table} WHERE namespace=?", (namespace,)).fetchone()[0] for table in TABLES)
                            preserved_protected_rows = selected - stage.execute("SELECT count(*) FROM replaceable").fetchone()[0]
                    if before and dry_run:
                        with tempfile.TemporaryFile() as rehearsal:
                            self._snapshot_to_fd(conn, rehearsal.fileno(), namespace)
                    elif before:
                        with self._transfer_file(before, output=True) as (outfd, _, _):
                            self._snapshot_to_fd(conn, outfd, namespace)
                    if replacement:
                        # Validate ID/UNIQUE collisions against untouched rows
                        # before removing the authorized selected namespace.
                        self._apply_stage(stage, conn, True, True, replacement=True)
                        if self._transfer_admin():
                            for table in TABLES:
                                conn.execute(f"DELETE FROM {table}" + (" WHERE namespace=?" if namespace else ""), (namespace,) if namespace else ())
                        else:
                            for table, ident in stage.execute("SELECT table_name,id FROM replaceable"):
                                conn.execute(f"DELETE FROM {table} WHERE id=? AND namespace=?", (ident, namespace))
                    # Dry runs execute the actual constraints in the transaction,
                    # then rollback, so they detect missing NOT NULL/UNIQUE values.
                    stats = self._apply_stage(stage, conn, overwrite, False)
                    if replacement or not dry_run:
                        self._rebuild_transfer_fts(conn, namespace)
                    if dry_run:
                        conn.rollback()
                        stats["inserted"] = stats["overwritten"] = 0
                return {"path": str(path), "dry_run": bool(dry_run), "overwrite": bool(overwrite), "namespace_override": namespace or None, "stats": stats, "table_counts": counts, "preserved_protected_rows": preserved_protected_rows, "previews": previews, **impact}
            finally:
                stage.close()

    @staticmethod
    def _empty_destination(conn):
        # New databases have one seed workspace, but no operator records.
        for table in TABLES:
            for row in conn.execute(f"SELECT * FROM {table} LIMIT 2"):
                if (table != "workspaces" or row["id"] != "ws_default" or row["namespace"] != "default"
                        or row["created_at"] != row["updated_at"] or _loads(row["metadata"]) != {"source": "default_namespace"}):
                    return False
        return True

    def _replacement_impact(self, stage, conn, namespace):
        def empty():
            return {"existing": 0, "incoming": 0, "replaced": 0}

        counts = {namespace: empty()} if namespace else {}
        for ns, number in stage.execute("SELECT namespace,count(*) FROM rows GROUP BY namespace"):
            counts.setdefault(ns, empty())["incoming"] = number
        for table in TABLES:
            where = " WHERE namespace=?" if namespace else ""
            for ns, number in conn.execute(f"SELECT namespace,count(*) FROM {table}{where} GROUP BY namespace", (namespace,) if namespace else ()):
                item = counts.setdefault(ns, empty())
                item["existing"] += number
                item["replaced"] += number
        if not self._transfer_admin():
            counts[namespace]["replaced"] = stage.execute("SELECT count(*) FROM replaceable").fetchone()[0]
        return {"affected_namespaces": sorted(counts), "row_counts": counts}

    def _check_removed_references(self, stage, conn, namespace):
        if not namespace:
            return
        stage.execute("CREATE TABLE removed(id TEXT PRIMARY KEY)")
        stage.execute("CREATE TABLE replaceable(table_name TEXT,id TEXT,PRIMARY KEY(table_name,id))")
        cache = {}
        for table in TABLES:
            for row in conn.execute(f"SELECT * FROM {table} WHERE namespace=?", (namespace,)):
                ident = row["id"]
                if not self._transfer_admin() and not self._export_row_safe(conn, table, row, namespace, True, cache):
                    continue
                stage.execute("INSERT INTO replaceable VALUES(?,?)", (table, ident))
                if not stage.execute("SELECT 1 FROM rows WHERE table_name=? AND id=?", (table, ident)).fetchone():
                    stage.execute("INSERT OR IGNORE INTO removed VALUES(?)", (ident,))
        if self._transfer_admin() and not stage.execute("SELECT 1 FROM removed LIMIT 1").fetchone():
            return
        stage.execute("CREATE INDEX replaceable_id ON replaceable(id)")

        def referenced(value, protected, depth=0):
            if depth > 32:
                raise ValueError("metadata nesting limit")
            if isinstance(value, str):
                # Even a same-ID replacement can invalidate a retained quote.
                candidates = "replaceable" if protected else "removed"
                return bool(stage.execute(f"SELECT 1 FROM {candidates} WHERE id=?", (value,)).fetchone())
            if isinstance(value, dict):
                return any(referenced(v, protected, depth + 1) for v in value.values())
            if isinstance(value, list):
                return any(referenced(v, protected, depth + 1) for v in value)
            return False
        for table in TABLES:
            for row in conn.execute(f"SELECT * FROM {table}"):
                protected = row["namespace"] == namespace
                if protected and (self._transfer_admin() or stage.execute("SELECT 1 FROM replaceable WHERE table_name=? AND id=?", (table, row["id"])).fetchone()):
                    continue
                values = dict(row)
                if any(referenced(values.get(key), protected) for key in ("session_id", "source_session", "peer_id")) or referenced(_loads(values.get("metadata") or "{}"), protected):
                    if protected:
                        raise ValueError("restore would replace evidence of a protected row")
                    raise ValueError("restore would break foreign references")

    def _logical_digest(self, conn):
        digest, counts = hashlib.sha256(), {}
        for table in TABLES:
            counts[table] = 0
            for row in conn.execute(f"SELECT * FROM {table} ORDER BY id"):
                digest.update((_json({"record_type": "row", "table": table, "row": dict(row)}) + "\n").encode())
                counts[table] += 1
                if sum(counts.values()) > MAX_ROWS:
                    raise ValueError("transfer exceeds resource limit")
        return {"sha256": digest.hexdigest(), "table_counts": counts, "records": sum(counts.values())}

    def _copy_private_archive(self, source, output_fd):
        total = 0
        with Path(source).open("rb") as incoming, os.fdopen(os.dup(output_fd), "wb") as outgoing:
            while True:
                chunk = incoming.read(MAX_LINE)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_BYTES:
                    raise ValueError("transfer exceeds resource limit")
                outgoing.write(chunk)

    def _snapshot_to_fd(self, source, output_fd, namespace, include_archived=True):
        # SQLite's stdlib API cannot openat(dir_fd). Build under a random private
        # scratch directory, close all SQLite handles, then publish via the secure
        # no-follow output FD. This works without Linux /proc descriptor paths.
        with tempfile.TemporaryDirectory(prefix="mann-snapshot-") as temp:
            candidate = Path(temp) / "snapshot.sqlite3"
            manifest = self._logical_snapshot(source, candidate, namespace, include_archived)
            self._rehearse_export(namespace, candidate=candidate)
            self._copy_private_archive(candidate, output_fd)
            return manifest

    @staticmethod
    def _scratch_store(destination):
        from .database import DatabaseMixin
        from ._legacy import _Store
        class Snapshot(DatabaseMixin, _Store):
            pass
        return Snapshot(Path(destination))

    def _rehearse_export(self, namespace, *, candidate=None, physical=False, stream=None):
        """Exercise the importer against an empty database, never the live writer."""
        with tempfile.TemporaryDirectory(prefix="mann-verify-") as temp:
            scratch = self._scratch_store(Path(temp) / "target.sqlite3")
            with scratch._connect() as conn, closing(sqlite3.connect(Path(temp) / "stage.sqlite3")) as stage, tempfile.TemporaryFile() as data:
                if candidate is not None:
                    with closing(sqlite3.connect(candidate.as_uri() + "?mode=ro&immutable=1", uri=True)) as src:
                        src.row_factory = sqlite3.Row
                        src.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_LINE)
                        src.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, MAX_LINE)
                        self._validate_sqlite_archive(src, namespace, physical, schema=conn)
                        exported = self._write_jsonl(src, data, namespace, True)
                        if exported["excluded_rows"]:
                            raise ValueError("incomplete SQLite recovery")
                    data.seek(0)
                    stream = data
                for table in TABLES:
                    conn.execute(f"DELETE FROM {table}")
                stage.execute(f"PRAGMA max_page_count={(MAX_BYTES * 2) // 4096}")
                stage.execute("CREATE TABLE rows(table_name TEXT,id TEXT,namespace TEXT,payload TEXT,PRIMARY KEY(table_name,id))")
                self._stage_jsonl(stream, stage, conn, namespace)
                self._validate_references(stage, conn, replacement=True, scope=namespace)
                self._apply_stage(stage, conn, True, False)
                scratch._rebuild_fts_locked(conn)
                conn.rollback()

    def _logical_snapshot(self, source, destination, namespace, include_archived=True):
        snapshot = self._scratch_store(destination)
        with snapshot._connect() as conn:
            page_size = conn.execute("PRAGMA page_size").fetchone()[0]
            conn.execute(f"PRAGMA max_page_count={MAX_BYTES // page_size}")
            copied, scanned, cache = 0, 0, {}
            blocked = self._export_filter(source, namespace, include_archived)
            for table in TABLES:
                conn.execute(f"DELETE FROM {table}")
                where, params = [], []
                if namespace:
                    where.append("namespace=?")
                    params.append(namespace)
                if not include_archived and table in ("memories", "conclusions"):
                    where.append("status='active'")
                query = f"SELECT * FROM {table}" + (" WHERE " + " AND ".join(where) if where else "")
                for row in source.execute(query, params):
                    scanned += 1
                    if scanned > MAX_ROWS:
                        raise ValueError("transfer exceeds resource limit")
                    if not self._export_row_safe(source, table, row, namespace or row["namespace"], include_archived, cache, blocked=blocked):
                        continue
                    copied += 1
                    if copied > MAX_ROWS or len(_json(dict(row)).encode()) > MAX_LINE:
                        raise ValueError("transfer exceeds resource limit")
                    columns = list(row.keys())
                    conn.execute(f"INSERT INTO {table}(" + ",".join(columns) + ") VALUES (" + ",".join("?" for _ in columns) + ")", tuple(row))
            snapshot._rebuild_fts_locked(conn)
            manifest = {**self._export_header(namespace, include_archived), **self._logical_digest(conn), "format": "mann_memory_sqlite"}
            # The row checksum alone cannot distinguish a single-namespace full
            # database from a filtered snapshot. Bind the scope and flags too.
            manifest["manifest_sha256"] = hashlib.sha256(_json(manifest).encode()).hexdigest()
            conn.execute("CREATE TABLE mann_memory_portability_manifest(manifest TEXT NOT NULL)")
            conn.execute("INSERT INTO mann_memory_portability_manifest VALUES(?)", (_json(manifest),))
        with snapshot._connect() as conn:
            conn.execute("ROLLBACK")
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        return manifest

    @_with_policy
    def backup_sqlite(self, output_path, *, namespace="", full=False, physical=False, policy=None):
        if type(physical) is not bool:
            raise ValueError("physical must be a boolean")
        namespace = self._archive_scope(namespace, full)
        if physical and not self._transfer_admin():
            raise PermissionError("physical backup requires administrator")
        if physical and namespace:
            raise ValueError("physical backup cannot select a namespace")
        with self._lock, self._connect() as src, self._transfer_file(output_path, output=True) as (fd, pinned, path):
            counts = {}
            if physical:
                # The SQLite backup API takes its own consistent read snapshot.
                src.rollback()
                with tempfile.TemporaryDirectory(prefix="mann-physical-") as temp:
                    candidate = Path(temp) / "snapshot.sqlite3"
                    dst = sqlite3.connect(candidate)
                    try:
                        os.chmod(candidate, 0o600)
                        src.backup(dst)
                        counts = self._all_table_counts(dst)
                    finally:
                        dst.close()
                    self._rehearse_export(namespace, candidate=candidate, physical=True)
                    self._copy_private_archive(candidate, fd)
            else:
                logical_manifest = self._snapshot_to_fd(src, fd, namespace)
                counts = logical_manifest["table_counts"]
            os.lseek(fd, 0, os.SEEK_SET)
            with os.fdopen(os.dup(fd), "rb") as fh:
                digest = hashlib.file_digest(fh, "sha256").hexdigest()
            manifest = {**self._export_header(namespace, True), "format": "mann_memory_sqlite_backup", "physical": physical, "table_counts": counts, "sha256": digest}
        from ._legacy import _now
        return {"path": str(path), "bytes": path.stat().st_size, "table_counts": counts, "schema_version": 1, "physical": bool(physical), "sha256": digest, "manifest": manifest, "created_at": _now()}

    @_with_policy
    def export_backup(self, output_dir, namespace="", include_archived=True, *, full=False, policy=None):
        namespace = self._archive_scope(namespace, full)
        with self._transfer_parent(output_dir, create=True) as (base, parent):
            try:
                os.stat(base.name, dir_fd=parent, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise ValueError("bundle destination already exists")
            pending = ".bundle-" + uuid.uuid4().hex
            os.mkdir(pending, mode=0o700, dir_fd=parent)
            try:
                result = self._write_bundle(base.with_name(pending), base, namespace, include_archived)
                os.rename(pending, base.name, src_dir_fd=parent, dst_dir_fd=parent)
            except BaseException:
                shutil.rmtree(pending, dir_fd=parent)
                raise
            os.fsync(parent)
            return result

    def _write_bundle(self, base, published, namespace, include_archived):
        jsonl = base / "memory.jsonl"
        database = base / "memory.sqlite3"
        # One source read transaction supplies both artifacts.
        with self._lock, self._connect() as src:
            with self._transfer_file(jsonl, output=True) as (fd, _, _), os.fdopen(os.dup(fd), "wb") as fh:
                exported = self._write_jsonl(src, fh, namespace, include_archived)
            with self._transfer_file(database, output=True) as (outfd, _, _):
                snapshot = self._snapshot_to_fd(src, outfd, namespace, include_archived)
                if snapshot["sha256"] != exported["sha256"]:
                    raise ValueError("bundle records differ")
        files = {}
        for key, path in (("jsonl", jsonl), ("sqlite", database)):
            with self._transfer_file(path) as (fd, _, _), os.fdopen(os.dup(fd), "rb") as fh:
                digest = hashlib.file_digest(fh, "sha256").hexdigest()
            files[key] = {"path": path.name, "bytes": path.stat().st_size, "sha256": digest}
        manifest = {"format": "mann_memory_export_backup", "format_version": 2, "schema_version": 1, "package_version": self._export_header(namespace, include_archived)["package_version"], "namespace": namespace or None, "table_counts": exported["table_counts"], "files": files}
        manifest_path = base / "manifest.json"
        with self._transfer_file(manifest_path, output=True) as (fd, _, _):
            with os.fdopen(os.dup(fd), "wb") as fh:
                fh.write((_json(manifest) + "\n").encode())
        checksums_path = base / "memory.sha256"
        checksums = "".join(f"{info['sha256']}  {info['path']}\n" for info in files.values())
        with self._transfer_file(checksums_path, output=True) as (fd, _, _):
            with os.fdopen(os.dup(fd), "wb") as fh:
                fh.write(checksums.encode())
        returned_files = {key: {**info, "path": str(published / info["path"])} for key, info in files.items()}
        for key, artifact in (("manifest", manifest_path), ("checksums", checksums_path)):
            with self._transfer_file(artifact) as (fd, _, _), os.fdopen(os.dup(fd), "rb") as fh:
                returned_files[key] = {"path": str(published / artifact.name), "bytes": artifact.stat().st_size, "sha256": hashlib.file_digest(fh, "sha256").hexdigest()}
        return {"bundle_dir": str(published), "manifest_path": returned_files["manifest"]["path"], "checksums_path": returned_files["checksums"]["path"], "schema_version": 1, "files": returned_files, "jsonl_export": {"path": returned_files["jsonl"]["path"], **exported}, "sqlite_backup": {"path": returned_files["sqlite"]["path"], "bytes": database.stat().st_size, "schema_version": 1, "table_counts": exported["table_counts"]}}

    def _validate_sqlite_archive(self, src, namespace, physical, *, schema):
        src.execute("PRAGMA trusted_schema=OFF")
        src.execute("PRAGMA query_only=ON")
        expected = {r[0]: (r[1], r[2]) for r in schema.execute("SELECT name,type,sql FROM sqlite_master") if r[0] != "mann_memory_portability_manifest"}
        from .retirement import _SCHEMA as retirement_schema
        # Physical snapshots may contain the built-in retirement queue. Never
        # execute or import these objects, or trust caller-provided definitions.
        for name, sql in src.execute("SELECT name,sql FROM sqlite_master WHERE type IN ('trigger','view')"):
            if not physical or name not in retirement_schema or retirement_schema[name] != sql:
                raise ValueError("unsafe backup schema")
        if physical:
            for name, sql in retirement_schema.items():
                expected[name] = (sql.split()[1].lower(), sql)
        actual = {r[0]: (r[1], r[2]) for r in src.execute("SELECT name,type,sql FROM sqlite_master") if r[0] != "mann_memory_portability_manifest"}
        optional_indexes = {"idx_turns_ns_created", "idx_memories_ns_updated", "idx_messages_ns_peer"}
        if any(name not in expected or expected[name] != definition for name, definition in actual.items()):
            raise ValueError("backup schema differs from audited schema")
        if set(expected) - set(actual) - optional_indexes - retirement_schema.keys():
            raise ValueError("incomplete backup schema")
        if src.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ValueError("invalid backup database")
        migrations = src.execute("SELECT version,name,metadata FROM schema_migrations ORDER BY version").fetchall()
        if len(migrations) != 1 or migrations[0][0] != 1 or migrations[0][1] != "initial_portable_schema" or not isinstance(_loads(migrations[0][2]), dict):
            raise ValueError("unsupported migration history")
        digest = self._logical_digest(src)
        if digest["records"] > MAX_ROWS:
            raise ValueError("transfer exceeds resource limit")
        embedded = src.execute("SELECT sql FROM sqlite_master WHERE name='mann_memory_portability_manifest'").fetchone()
        if embedded:
            if embedded[0] != "CREATE TABLE mann_memory_portability_manifest(manifest TEXT NOT NULL)":
                raise ValueError("invalid SQLite manifest schema")
            rows = src.execute("SELECT manifest FROM mann_memory_portability_manifest").fetchmany(2)
            if len(rows) != 1:
                raise ValueError("invalid SQLite manifest")
            manifest = _loads(rows[0][0])
            if not isinstance(manifest, dict) or manifest.get("format") != "mann_memory_sqlite" or manifest.get("format_version") != 2 or manifest.get("schema_version") != 1 or manifest.get("tables") != list(TABLES):
                raise ValueError("unsupported SQLite manifest")
            if any(manifest.get(k) != v for k, v in digest.items()):
                raise ValueError("SQLite manifest checksum mismatch")
            if physical or "namespace" not in manifest or manifest["namespace"] != (namespace or None):
                raise PermissionError("SQLite manifest namespace mismatch")
            checksum = manifest.pop("manifest_sha256", None)
            # Legacy scoped snapshots can be confined to the exact requested
            # namespace. Never widen an unbound legacy manifest to full scope.
            if (not namespace or checksum is not None) and checksum != hashlib.sha256(_json(manifest).encode()).hexdigest():
                raise ValueError("SQLite scope checksum mismatch")
            if not namespace and (manifest.get("include_archived") is not True or manifest.get("unsafe_rows_excluded") is not False):
                raise ValueError("full replacement requires an unfiltered archive")
            self._check_filtered_history(manifest, digest["table_counts"])
        elif not physical:
            raise ValueError("SQLite manifest required")
        if namespace:
            for table in TABLES + ("memories_fts", "turns_fts", "messages_fts", "conclusions_fts"):
                if src.execute(f"SELECT 1 FROM {table} WHERE namespace IS NOT ? LIMIT 1", (namespace,)).fetchone():
                    raise PermissionError("foreign namespace in scoped archive")
        # FTS is derived: compare all logical columns to the authoritative rows,
        # never trust imported virtual-table contents or SQL for rebuilding it.
        queries = {
            "memories_fts": "SELECT id,namespace,memory_type,content,COALESCE(source,'') FROM memories WHERE status='active'",
            "turns_fts": "SELECT id,namespace,COALESCE(session_id,''),'User: '||COALESCE(user_content,'')||char(10)||'Assistant: '||COALESCE(assistant_content,'') FROM turns",
            "messages_fts": "SELECT id,namespace,COALESCE(session_id,''),COALESCE(peer_id,''),role,content FROM messages",
            "conclusions_fts": "SELECT id,namespace,COALESCE(session_id,''),COALESCE(peer_id,''),scope,content FROM conclusions WHERE status='active'",
        }
        for table, query in queries.items():
            primary = src.execute(query + " ORDER BY id")
            derived = src.execute(f"SELECT * FROM {table} ORDER BY id")
            while True:
                a, b = primary.fetchone(), derived.fetchone()
                if a is None and b is None:
                    break
                if a is None or b is None or tuple(a) != tuple(b):
                    raise ValueError("backup FTS differs from primary rows")
        return digest

    @_with_policy
    def restore_sqlite(self, input_path, *, namespace="", physical=False, full=False, dry_run=False, policy=None):
        if type(physical) is not bool or type(dry_run) is not bool:
            raise ValueError("physical and dry_run must be booleans")
        namespace = self._archive_scope(namespace, full)
        if physical:
            if not self._transfer_admin():
                raise PermissionError("physical restore requires administrator")
            if namespace:
                raise ValueError("physical restore cannot select a namespace")
        # Even administrator physical archives are applied as allowlisted logical
        # rows in one transaction. Imported schema/code/pages never replace the
        # live database, avoiding unsafe file replacement and enabling rollback.
        bundle = self._verify_bundle_member(input_path, "sqlite")
        if bundle is not None and (physical or bundle.get("namespace", ...) != (namespace or None)):
            raise PermissionError("bundle scope mismatch")
        with self._transfer_file(input_path) as (fd, _, path), tempfile.TemporaryDirectory(prefix="mann-restore-") as scratch:
            # Copy the protected, sidecar-free input descriptor into a private
            # stable path for SQLite. Never let SQLite follow a caller path, and
            # never rely on Linux-only /proc/self/fd names for portability.
            private_input = Path(scratch) / "incoming.sqlite3"
            copied = 0
            outfd = os.open(private_input, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(outfd, "wb") as outgoing:
                while True:
                    chunk = os.read(fd, MAX_LINE)
                    if not chunk:
                        break
                    copied += len(chunk)
                    if copied > MAX_BYTES:
                        raise ValueError("transfer exceeds resource limit")
                    outgoing.write(chunk)
            src = sqlite3.connect(private_input.as_uri() + "?mode=ro&immutable=1", uri=True)
            try:
                src.row_factory = sqlite3.Row
                src.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_LINE)
                src.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, MAX_LINE)
                with self._scratch_store(Path(scratch) / "schema.sqlite3")._connect() as schema:
                    digest = self._validate_sqlite_archive(src, namespace, physical, schema=schema)
                if bundle and bundle.get("table_counts") != digest["table_counts"]:
                    raise ValueError("bundle records differ")
                temp = Path(input_path).parent / (".restore-" + uuid.uuid4().hex + ".jsonl")
                with self._transfer_file(temp, output=True) as (outfd, _, _), os.fdopen(os.dup(outfd), "wb") as fh:
                    exported = self._write_jsonl(src, fh, namespace, True)
                    if exported["excluded_rows"]:
                        raise ValueError("incomplete SQLite recovery")
                try:
                    before = Path(input_path).parent / ("pre-restore-" + uuid.uuid4().hex + ".sqlite3")
                    # Authority to replace is not an instruction to replace.
                    allow_full = full or physical
                    result = self._import_jsonl(str(temp), namespace, dry_run, True, replacement=True, before=str(before), allow_full=allow_full)
                finally:
                    temp.unlink(missing_ok=True)
                return {**result, "path": str(path), "restored_from": str(path), "pre_restore_backup": None if dry_run else str(before), "schema_version": 1, "physical_source": physical, "applied_logically": not dry_run}
            except sqlite3.DatabaseError:
                raise ValueError("invalid backup database") from None
            finally:
                src.close()
