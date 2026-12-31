"""Retirement and pending edits must survive repeated scoped transfers."""
import json

import pytest

from mann_memory import AccessPolicy, LocalSQLiteMemoryProvider, _Store
from mann_memory.security import trusted_runtime_author


def transfers(tmp_path, store, suffix, history, admin=False):
    policy = AccessPolicy(namespace='alpha', transfer_root=tmp_path, trusted_admin=admin)
    yield store
    for hop in (1, 2):
        bundle = tmp_path / f'bundle-{hop}'
        store.export_backup(bundle, namespace='alpha', include_archived=history, policy=policy)
        store = _Store(tmp_path / f'copy-{hop}.db')
        path = bundle / f'memory.{suffix}'
        if suffix == 'jsonl':
            store.import_jsonl(path, namespace='alpha', dry_run=False, policy=policy)
        else:
            store.restore_sqlite(path, namespace='alpha', policy=policy)
        yield store


@pytest.mark.parametrize('suffix', ['sqlite3', 'jsonl'])
@pytest.mark.parametrize('admin,history', [(False, True), (True, True), (False, False)])
def test_excluded_tombstone_cannot_revive_sync_evidence(tmp_path, suffix, admin, history):
    provider = LocalSQLiteMemoryProvider({'namespace': 'alpha', 'db_path': str(tmp_path / 'source.db'),
                                          'auto_dream': False})
    provider.initialize('sample', hermes_home=str(tmp_path))
    provider.sync_turn('I prefer carefully documented local software.', 'Noted.',
                       turn_author={'id': 'alice', 'is_bot': False})
    source = _Store(tmp_path / 'source.db')
    message, = source.search_messages('documented', 'alpha')
    assert source.search_turns('documented', 'alpha')
    assert json.loads(message['metadata'])['provenance']['verified_user']
    fact = source.add_memory('The user prefers carefully documented local software.', 'alpha')
    claim = source.add_conclusion(fact['content'], 'alpha', certainty='explicit', premises=[
        {'type': 'memory', 'id': fact['id']}, {'type': 'message', 'id': message['id']}])
    assert not json.loads(claim['metadata'])['review_required']
    source.update_memory(fact['id'], status='archived')
    source.update_conclusion_status(claim['id'], 'deleted')
    keep = source.add_memory('Copper marker.', 'alpha')
    source.add_message('Unrelated cobalt note.', 'alpha', role='user')
    for hop, store in enumerate(transfers(tmp_path, source, suffix, history, admin)):
        with store._connect() as conn:
            assert conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
            assert not conn.execute('PRAGMA foreign_key_check').fetchall()
        assert not store.search_messages('documented', 'alpha')
        assert not store.search_turns('documented', 'alpha')
        assert store.search_messages('cobalt', 'alpha')
        if hop and not admin:
            archive = (tmp_path / f'bundle-{hop}' / f'memory.{suffix}').read_bytes()
            assert message['content'].encode() not in archive
            assert claim['id'].encode() not in archive
        assert [m['id'] for m in store.search_memories('Copper', 'alpha')] == [keep['id']]


@pytest.mark.parametrize('suffix', ['sqlite3', 'jsonl'])
@pytest.mark.parametrize('history', [True, False])
def test_restored_wording_remains_searchable_but_pending(tmp_path, suffix, history):
    source = _Store(tmp_path / 'source.db')
    green = 'The user prefers green project folders.'
    with trusted_runtime_author({'id': 'alice', 'is_bot': False}):
        evidence = source.add_message('I prefer green project folders.', 'alpha', role='user')
    proposal = source.add_proposal(green, 'alpha', 'preference', evidence['content'], metadata={
        'certainty': 'explicit', 'premises': [{'type': 'message', 'id': evidence['id']}],
    })
    fact = source.review_proposal(proposal['id'], 'approve')['memory']
    assert not json.loads(fact['metadata'])['review_required']
    claim = source.add_conclusion(green, 'alpha', certainty='explicit', premises=[
        {'type': 'memory', 'id': fact['id'], 'quote': green}])
    assert not json.loads(claim['metadata'])['review_required']
    source.update_memory(fact['id'], content='The user prefers red project folders.')
    assert source.search_memories('red', 'alpha')
    source.update_memory(fact['id'], content=green)
    for store in transfers(tmp_path, source, suffix, history):
        row, = store.search_memories('green', 'alpha')
        assert row['id'] == fact['id'] and row['status'] == 'active'
        meta = json.loads(row['metadata'])
        assert meta['pending_review'] and meta['review_required']
        assert meta['confirmation_status'] == 'unverified'
        assert not meta.get('premises') and not meta.get('proposal_id')
        assert not meta['evidence_integrity']['supported'] and not meta.get('manual_review')
        assert not store.search_messages('green', 'alpha')
        assert not store.search_conclusions('green', 'alpha')
        assert not store.reason_context('green', 'alpha')['what_we_know']


@pytest.mark.parametrize('history', [True, False])
def test_switch_correction(tmp_path, history):
    source = _Store(tmp_path / 'switch.db')
    green = 'The switch is green.'
    fact = source.add_memory(green, 'alpha')
    claim = source.add_conclusion(green, 'alpha', certainty='explicit', premises=[
        {'type': 'memory', 'id': fact['id'], 'quote': green}])
    assert not json.loads(claim['metadata'])['review_required']
    source.update_memory(fact['id'], content='The switch is red.')
    source.update_memory(fact['id'], content=green)
    for store in transfers(tmp_path, source, 'sqlite3', history):
        row, = store.search_memories('switch', 'alpha')
        assert row['status'] == 'active' and row['content'] == green
        assert json.loads(row['metadata'])['pending_review']
        assert not store.reason_context('switch', 'alpha')['what_we_know']
