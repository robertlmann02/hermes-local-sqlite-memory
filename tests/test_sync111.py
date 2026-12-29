"""Synchronized history and automatic consolidation regression checks."""
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from mann_memory import LocalSQLiteMemoryProvider
from mann_memory.security import trusted_runtime_author


FACT = 'I prefer plain tea every morning.'
ALICE = {'id': 'alice', 'is_bot': False}
BOB = {'id': 'bob', 'is_bot': False}


def provider(root, namespace='alpha'):
    p = LocalSQLiteMemoryProvider({'db_path': str(root / 'sync.db'), 'namespace': namespace})
    p.initialize('sample', hermes_home=str(root))
    return p


def test_sync_rolls_back_and_retries(tmp_path):
    p = provider(tmp_path)
    with sqlite3.connect(tmp_path / 'sync.db') as db:
        db.execute("""CREATE TRIGGER reject BEFORE INSERT ON messages WHEN NEW.role='assistant'
                    BEGIN SELECT RAISE(ABORT, 'fixture'); END""")
        p.sync_turn(FACT, 'Reply', turn_author=ALICE)
        for table in ('turns', 'turns_fts', 'messages', 'messages_fts', 'peers', 'memory_sessions'):
            assert not db.execute(f'SELECT 1 FROM {table}').fetchone()
        db.execute('DROP TRIGGER reject')
        p.sync_turn(' \n', ' Reply ', turn_author=ALICE)
        p.sync_turn(' ', '\t')
        p.sync_turn(FACT, 'Answer', turn_author=ALICE)
        assert db.execute('SELECT count(*) FROM turns').fetchone() == (2,)
        assert db.execute('''SELECT m.role, m.content FROM messages m JOIN turns t
              ON json_extract(m.metadata, '$.turn_id')=t.id ORDER BY m.rowid''').fetchall() == [
            ('assistant', 'Reply'), ('user', FACT), ('assistant', 'Answer')]


def test_atomic_visibility(tmp_path):
    store = provider(tmp_path)._store._target
    with sqlite3.connect(tmp_path / 'sync.db') as db:
        with pytest.raises(ValueError, match='fixture'):
            with store.atomic():
                store.add_memory(FACT, 'alpha')
                assert store.search_memories('tea', 'alpha')
                assert not db.execute('SELECT 1 FROM memories').fetchone()
                raise ValueError('fixture')
        assert not store.search_memories('tea', 'alpha')


def test_concurrent_replay_is_scoped_not_content_dedup(tmp_path):
    p, other = provider(tmp_path), provider(tmp_path)
    event = [{'role': 'user', 'content': FACT, 'id': 'sample-event'}]

    def send(target, transcript=event, author=ALICE, session='sample'):
        target.sync_turn(FACT, 'OK', session_id=session, messages=transcript, turn_author=author)

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(send, (p, other)))
    send(provider(tmp_path))
    send(p, author=BOB)
    send(p, session='elsewhere')
    send(provider(tmp_path, 'beta'))
    send(p, event + [dict(event[0], id='second')])
    for _ in range(2):
        send(p, event + [{'role': 'user', 'content': FACT}])
    with sqlite3.connect(tmp_path / 'sync.db') as db:
        for table, count in [('turns', 7), ('turns_fts', 7), ('messages', 14), ('messages_fts', 14)]:
            assert db.execute(f'SELECT count(*) FROM {table}').fetchone() == (count,)
        assert db.execute('SELECT count(*) FROM turns WHERE namespace="beta"').fetchone() == (1,)


@pytest.mark.parametrize('scope', ['session_id', 'peer_id'])
def test_filter_before_limit(tmp_path, scope):
    p = provider(tmp_path)
    for _ in range(2):
        p.sync_turn(FACT, '', session_id='tea', turn_author=ALICE)
        p.sync_turn('I prefer plain coffee every morning.', '', session_id='coffee', turn_author=BOB)
    with sqlite3.connect(tmp_path / 'sync.db') as db:
        db.execute("UPDATE messages SET created_at='2000' WHERE content=?", (FACT,))
        peer = db.execute('SELECT peer_id FROM messages WHERE content=?', (FACT,)).fetchone()[0]
    filters = {scope: 'tea' if scope == 'session_id' else peer}
    result = p._store.extract_conclusions('alpha', limit=1, dry_run=True, **filters)
    assert result['inspected_messages'] == 1
    assert result['proposals'][0]['peer_id'] == peer
    if scope == 'peer_id':
        assert p._store.dream_cycle('alpha', peer_id=peer, limit=2)['dreamed_messages'] == 2


def test_same_statement_different_authors_without_peer_handles(tmp_path):
    store = provider(tmp_path)._store._target
    for author in (ALICE, BOB):
        with trusted_runtime_author(author):
            store.add_message(FACT, 'alpha')
        result = store.extract_conclusions('alpha')
        assert result['created_conclusions'] == 1
        meta = json.loads(result['conclusions'][0]['metadata'])
        assert meta['attribution']['author_ids'] == [author['id']]
    assert store.extract_conclusions('alpha')['created_conclusions'] == 0


def test_automatic_patterns_are_per_speaker(tmp_path):
    p = provider(tmp_path)
    for author in (ALICE, BOB):
        for _ in range(2):
            p.sync_turn(FACT, '', turn_author=author)
    assert p._store.extract_conclusions('alpha', dry_run=True)['proposed_conclusions'] == 2
    p.on_session_end([])
    rows = p._store.search_conclusions('tea', 'alpha')
    for certainty in ('explicit', 'inductive'):
        group = [r for r in rows if json.loads(r['metadata'])['certainty'] == certainty]
        assert len(group) == 2
        assert len({r['peer_id'] for r in group}) == 2
        assert {tuple(json.loads(r['metadata'])['attribution']['author_ids']) for r in group} == {('alice',), ('bob',)}
    assert p._store.dream_cycle('alpha')['created_conclusions'] == 0
    assert p._store.auto_dream_state('alpha')['last_auto_dream'] == {'created_conclusions': 4}


def test_different_users_distinct_identity_slots(tmp_path):
    p = provider(tmp_path)
    for author, city in [(ALICE, 'Paris'), (BOB, 'London')]:
        p.sync_turn(f'My hometown is {city}.', '', turn_author=author)
    p._store.extract_conclusions('alpha')
    rows = p._store.search_conclusions('hometown', 'alpha')
    assert len(rows) == 2
    assert not any(json.loads(r['metadata']).get('conflicts_with') for r in rows)
