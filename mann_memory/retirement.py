"""Disposable reverse index for non-active claims. Never import index rows.

Native triggers enqueue changed owners even for raw SQLite writes. Refresh in
bounded batches under the store's BEGIN IMMEDIATE before consulting the index.
Only the initial upgrade touches the full history. No Python SQL functions are
needed to read, back up or write the file.
"""
import hashlib


_TABLES = ('memories', 'conclusions')
_SCHEMA = {
    'retirement_pending': '''CREATE TABLE retirement_pending(
        owner TEXT, rid TEXT, PRIMARY KEY(owner,rid)) WITHOUT ROWID''',
    'retirement_keys': '''CREATE TABLE retirement_keys(
        owner TEXT, rid TEXT, namespace TEXT, kind TEXT, value TEXT,
        PRIMARY KEY(owner,rid,kind,value)) WITHOUT ROWID''',
    'idx_retirement_lookup': 'CREATE INDEX idx_retirement_lookup ON retirement_keys(namespace,kind,value)',
}
for table in _TABLES:
    for action, alias in [('INSERT', 'NEW'), ('DELETE', 'OLD'),
                          ('UPDATE OF id,namespace,status,metadata,content', 'OLD'),
                          ('UPDATE OF id,namespace,status,metadata,content', 'NEW')]:
        name = f'retire_{table}_{action.split()[0]}_{alias}'
        _SCHEMA[name] = f'''CREATE TRIGGER {name} AFTER {action} ON {table}
            WHEN {alias}.status!='active' BEGIN
            INSERT OR IGNORE INTO retirement_pending VALUES('{table}',{alias}.id);
            END'''


def install(conn):
    existing = {r[0] for r in conn.execute('SELECT name FROM sqlite_master')}
    if existing.issuperset(_SCHEMA):
        return
    for name, sql in _SCHEMA.items():
        if name not in existing:
            conn.execute(sql)
    conn.execute('DELETE FROM retirement_keys')
    for table in _TABLES:
        conn.execute(f"INSERT OR IGNORE INTO retirement_pending SELECT ?,id FROM {table} WHERE status!='active'", (table,))
    _refresh(conn)


def _digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def _copy_key(session, role, content):
    import json
    return _digest(json.dumps([session or '', role, content]))


def _copies(conn, namespace, kind, rid):
    from .reasoning import _meta
    if kind == 'message':
        msg = conn.execute('SELECT * FROM messages WHERE namespace=? AND id=?', (namespace, rid)).fetchone()
        if msg:
            turn_id = _meta(dict(msg)).get('turn_id')
            if isinstance(turn_id, str) and turn_id:
                yield 'turn', turn_id
            else:
                # Before stable links the only safe discriminator was the
                # same namespace, session, speaker role and full stored text.
                yield 'legacy_turn', _copy_key(msg['session_id'], msg['role'], msg['content'])
    elif kind == 'turn':
        turn = conn.execute('SELECT * FROM turns WHERE namespace=? AND id=?', (namespace, rid)).fetchone()
        if turn:
            for role in ('user', 'assistant'):
                if turn[role + '_content']:
                    yield 'legacy_message', _copy_key(turn['session_id'], role, turn[role + '_content'])


def _refresh(conn):
    from .reasoning import _key, _legacy, _meta
    while True:
        batch = conn.execute('SELECT owner,rid FROM retirement_pending LIMIT 128').fetchall()
        if not batch:
            return
        for table, rid in batch:
            if table not in _TABLES:
                raise ValueError('invalid retirement owner')
            conn.execute('DELETE FROM retirement_keys WHERE owner=? AND rid=?', (table, rid))
            source = conn.execute(f"SELECT * FROM {table} WHERE id=? AND status!='active'", (rid,)).fetchone()
            if source:
                row = dict(source)
                meta = _meta(row)
                keys = {('text', _digest(_key(row['content'])))}
                # The native entry, not every independently recorded fact
                # with the same wording, was replaced. Explicit forget wins.
                if (table == 'memories' and row['status'] == 'archived'
                        and row['source'] == 'builtin_memory' and meta.get('mirror_retired')):
                    keys = {('memory', rid), ('mirror_text', _digest(_key(row['content'])))}
                # Only an exact hygiene archive with a real matching survivor
                # is redundant. Deletes and independent tombstones still win.
                if (table == 'memories' and row['status'] == 'archived'
                        and meta.get('cleanup_reason') == 'memory_hygiene archived duplicate active memory'
                        and isinstance(meta.get('duplicate_of'), str)):
                    survivor = conn.execute("SELECT content FROM memories WHERE namespace=? AND id=? "
                                            "AND memory_type=? AND status='active'",
                                            (row['namespace'], meta['duplicate_of'], row['memory_type'])).fetchone()
                    if survivor and _key(survivor[0]) == _key(row['content']):
                        keys.clear()
                if keys:
                    for ref in _legacy()._normalize_premises(meta.get('premises')):
                        keys.add((ref['type'], ref['id']))
                        keys.update(_copies(conn, row['namespace'], ref['type'], ref['id']))
                conn.executemany('INSERT INTO retirement_keys VALUES(?,?,?,?,?)',
                                 [(table, rid, row['namespace'], kind, value) for kind, value in keys])
            conn.execute('DELETE FROM retirement_pending WHERE owner=? AND rid=?', (table, rid))


class Retirement:
    def __init__(self, store, namespace):
        self.store = store
        self.namespace = namespace
        with store._lock, store._connect() as conn:
            schema = dict(conn.execute('SELECT name,sql FROM sqlite_master'))
            self.incomplete = any(schema.get(name) != sql for name, sql in _SCHEMA.items())

    def _matches(self, keys):
        if self.incomplete:
            return True
        with self.store._lock, self.store._connect() as conn:
            _refresh(conn)
            return any(conn.execute('SELECT 1 FROM retirement_keys WHERE namespace=? AND kind=? AND value=? LIMIT 1',
                                    (self.namespace, kind, value)).fetchone() for kind, value in keys)

    def __contains__(self, key):
        return self._matches([key if isinstance(key, tuple) else ('text', _digest(key))])

    def memory_blocked(self, row):
        """An edit can invalidate proof without forgetting its source record."""
        from .reasoning import _key, _meta
        meta = _meta(row)
        text = _key(row['content'])
        if not (meta.get('pending_review') and meta.get('review_required')
                and meta.get('confirmation_status') == 'unverified' and not meta.get('premises')):
            return text in self
        if self.incomplete:
            return True
        with self.store._lock, self.store._connect() as conn:
            _refresh(conn)
            for owner in conn.execute('''SELECT c.status, c.metadata FROM retirement_keys k
                    LEFT JOIN conclusions c ON k.owner='conclusions' AND c.id=k.rid AND c.namespace=k.namespace
                    WHERE k.namespace=? AND k.kind='text' AND k.value=?''', (self.namespace, _digest(text))):
                data = _meta(dict(owner))
                if (owner['status'] != 'archived' or not data.get('recall_blocked')
                        or data.get('invalidated_by_edit') != row['id']):
                    return True
        return False

    def blocked(self, kind, row):
        from .reasoning import _meta, _key
        keys = [(kind, row['id'])]
        if kind == 'turn':
            for role in ('user', 'assistant'):
                text = row.get(role + '_content')
                if text:
                    keys.append(('text', _digest(_key(text))))
                    keys.append(('mirror_text', _digest(_key(text))))
                    keys.append(('legacy_turn', _copy_key(row.get('session_id'), role, text)))
        else:
            keys.append(('text', _digest(_key(row.get('content')))))
            if kind == 'message':
                keys.append(('mirror_text', _digest(_key(row['content']))))
                turn_id = _meta(row).get('turn_id')
                if isinstance(turn_id, str) and turn_id:
                    keys.append(('turn', turn_id))
                else:
                    keys.append(('legacy_message', _copy_key(row.get('session_id'), row['role'], row['content'])))
        return self._matches(keys)
