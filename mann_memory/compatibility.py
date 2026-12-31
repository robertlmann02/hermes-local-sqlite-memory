"""Offline, administrator-only recovery of legacy historical evidence."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import tempfile

from ._legacy import _now
from .portability import MAX_BYTES, MAX_LINE, _json, _loads
from .storage import _Store


class _InvalidReferences(ValueError):
    pass


class _RecoveryStore(_Store):
    def _validate_references(self, *args, **kwargs):
        try:
            return super()._validate_references(*args, **kwargs)
        except (ValueError, TypeError) as exc:
            raise _InvalidReferences('invalid legacy references') from exc


def _detach_stale_quotes(db):
    """Work only on a private disposable copy. Leave every other edge for validation."""
    count = changed = 0
    timestamp = _now()
    for row in db.execute("SELECT id, namespace, metadata FROM conclusions WHERE status='archived'"):
        meta = _loads(row['metadata'])
        if not isinstance(meta, dict) or not isinstance(meta.get('premises'), list):
            continue
        if len(meta['premises']) > 1000:
            continue  # Never shrink an out-of-bounds list into a valid one.
        audit = []
        for index, premise in enumerate(meta['premises']):
            if not isinstance(premise, dict) or premise.get('type') != 'memory':
                continue
            quote, ident = premise.get('quote'), premise.get('id')
            if not isinstance(quote, str) or not quote or not isinstance(ident, str):
                continue
            if not ident or len(ident) > 160 or set(premise) != {'type', 'id', 'quote'}:
                continue
            memory = db.execute("SELECT content FROM memories WHERE namespace=? AND id=? AND status='active'",
                                (row['namespace'], ident)).fetchone()
            # Match the importer's four-field evidence text for memory rows.
            if memory and quote not in '\n'.join((memory[0], '', '', '')):
                audit.append({'index': index, 'original_premise': premise})
        if audit:
            stale = {entry['index'] for entry in audit}
            meta['premises'] = [p for i, p in enumerate(meta['premises']) if i not in stale]
            history = meta.setdefault('legacy_recovery_history', [])
            if not isinstance(history, list):
                raise ValueError('invalid recovery history')
            history.append({'at': timestamp, 'reason': 'outdated_memory_quote', 'changes': audit,
                            'previous_integrity': meta.get('evidence_integrity')})
            meta.update(review_required=True, recall_blocked=True, confirmation_status='unverified',
                        evidence_integrity={'valid': False, 'supported': False, 'errors': ['source_corrected']})
            db.execute('UPDATE conclusions SET metadata=? WHERE id=?', (_json(meta), row['id']))
            changed += 1
            count += len(audit)
    return count, changed


def legacy_recovery(source, *, admin=False, apply=False, output=None):
    """Preview by default. Never initialize, migrate, or write the input database."""
    if admin is not True:
        raise PermissionError('offline administration required')
    if type(apply) is not bool or apply != (output is not None):
        raise ValueError('apply requires an explicit new output')
    with tempfile.TemporaryDirectory(prefix='mann-legacy-') as temp:
        directory = Path(temp)
        store = _RecoveryStore(directory / 'schema.db')
        private = directory / 'offline.db'
        with store._transfer_file(source) as (fd, _, _), private.open('xb') as copy:
            while chunk := os.read(fd, MAX_LINE):
                if copy.tell() + len(chunk) > MAX_BYTES:
                    raise ValueError('source too large')
                copy.write(chunk)
        candidate = directory / 'candidate.db'
        with closing(sqlite3.connect(private)) as db:
            db.row_factory = sqlite3.Row
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_LINE)
            db.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, MAX_LINE)
            with store._connect() as schema:
                digest = store._validate_sqlite_archive(db, '', True, schema=schema)
            db.execute('PRAGMA query_only=OFF')
            quotes, rows = _detach_stale_quotes(db)
            manifest = store._logical_snapshot(db, candidate, '')
            if manifest['table_counts'] != digest['table_counts']:
                raise ValueError('incomplete recovery')
        report = dict(outdated_quotes=quotes, affected_conclusions=rows, applied=False,
                      repairable=False, blocked=False, invalid_references=False)
        try:
            store._rehearse_export('', candidate=candidate)
        except ValueError as exc:
            # Do not echo SQL, paths, evidence or attacker-controlled values.
            report['blocked'] = True
            report['invalid_references'] = isinstance(exc, _InvalidReferences)
            return report
        report['repairable'] = bool(quotes)
        if apply and output is not None and quotes:
            if Path(output).name.endswith(('-wal', '-shm', '-journal')):
                raise ValueError('unsafe backup destination')
            with store._transfer_file(output, output=True) as (fd, _, _):
                store._copy_private_archive(candidate, fd)
            report['applied'] = True
        return report
