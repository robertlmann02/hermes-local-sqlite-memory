"""Correction, conflict and factual recall regressions."""
import json
import sqlite3

import pytest

from mann_memory import LocalSQLiteMemoryProvider, _Store
from mann_memory.security import trusted_runtime_author


@pytest.fixture
def store(tmp_path):
    return _Store(tmp_path / 'edit.db')


def claim(store, memory, **links):
    return store.add_conclusion(memory['content'], 'alpha', certainty='explicit', metadata=links,
                                premises=[{'type': 'memory', 'id': memory['id'], 'quote': memory['content']}])


def test_disputes_apply_outside_rank_window_and_cannot_be_reproved(store):
    first = store.add_memory('The switch is amber.', 'alpha')
    second = store.add_memory('The switch is green.', 'alpha')
    left = claim(store, first)
    claim(store, second, contradicts=[left['id']])
    assert not store.reason_context('amber', 'alpha', limit=1)['what_we_know']
    assert not store.graph_context('green', 'alpha')['memories']
    assert json.loads(claim(store, first)['metadata'])['review_required']
    assert not store.build_representation('alpha')['source_count']
    assert store.add_memory(first['content'], 'beta')['content'] in store.reason_context('amber', 'beta')['what_we_know']


def test_manual_review_caveat_in_each_rendering(tmp_path):
    provider = LocalSQLiteMemoryProvider({'db_path': str(tmp_path / 'render.db'), 'namespace': 'alpha'})
    provider.initialize('sample', hermes_home=str(tmp_path))
    store = provider._store
    proposal = store.add_proposal('The label is mauve.', 'alpha', 'fact', 'manual')
    store.review_proposal(proposal['id'], 'approve')
    store.add_memory('The label is printed.', 'alpha')
    rendered = json.loads(provider.handle_tool_call('mann_memory_context', {'query': 'label'}))['context']
    for text in (rendered, provider.prefetch('label')):
        text = text.replace('\\n', '\n')
        pending = next(line for line in text.splitlines() if 'mauve' in line)
        assert 'unverified' in pending.lower()
        assert 'unverified' not in next(line for line in text.splitlines() if 'printed' in line).lower()


def test_correction_detaches_old_approval_and_invalidates_dependencies(store):
    with trusted_runtime_author({'id': 'alice', 'is_bot': False}):
        message = store.add_message('I prefer carefully documented local software.', 'alpha', role='user')
    original = 'The user prefers carefully documented local software.'
    proposal = store.add_proposal(original, 'alpha', 'preference', message['content'], metadata={
        'certainty': 'explicit', 'premises': [{'type': 'message', 'id': message['id']}],
    })
    approved = store.review_proposal(proposal['id'], 'approve')
    memory = approved['memory']
    direct = claim(store, memory)
    assert original in store.build_representation('alpha')['content']
    edited = store.update_memory(memory['id'], content='The user prefers thoroughly tested online software.')
    meta = json.loads(edited['metadata'])
    assert meta['review_required'] and meta['confirmation_status'] == 'unverified'
    assert not meta.get('premises') and not meta.get('proposal_id')
    assert store.search_memories('online', 'alpha')[0]['id'] == memory['id']
    assert not store.reason_context('online', 'alpha')['what_we_know']
    assert not store.search_conclusions('local', 'alpha')
    assert json.loads(claim(store, edited)['metadata'])['review_required']
    assert not store.extract_conclusions('alpha')['created_conclusions']
    with store._connect() as conn:
        assert original not in conn.execute('SELECT content FROM representations').fetchone()[0]
        for prior in (direct, approved['conclusion']):
            assert not conn.execute('SELECT 1 FROM conclusions_fts WHERE id=?', (prior['id'],)).fetchone()


def test_failed_invalidation_rolls_back_edit_and_fts(store):
    memory = store.add_memory('The marker is amber.', 'alpha')
    claim(store, memory)
    store.build_representation('alpha')
    with store._connect() as conn:
        conn.execute("""CREATE TRIGGER fail_card BEFORE UPDATE ON representations
            BEGIN SELECT RAISE(ABORT, 'test'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        store.update_memory(memory['id'], content='The marker is green.')
    assert store.search_memories('amber', 'alpha')[0]['content'] == memory['content']
    assert not store.search_memories('green', 'alpha')
    assert store.search_conclusions('amber', 'alpha')


def test_edit_preserves_custom_metadata_but_not_verified_attribution(store):
    memory = store.add_memory('The marker is amber.', 'alpha', metadata={'project': 'riverview', 'verified': True})
    updated = store.update_memory(memory['id'], content='The marker is green.')
    meta = json.loads(updated['metadata'])
    assert meta.get('project') == 'riverview' and 'verified' not in meta
    assert meta['pending_review'] and not store.reason_context('green', 'alpha')['what_we_know']


def test_duplicate_message_claim_cannot_bypass_conflict(store):
    with trusted_runtime_author({'id': 'alice', 'is_bot': False}):
        message = store.add_message('I prefer carefully documented local software.', 'alpha', role='user')
    original = store.extract_conclusions('alpha')['conclusions'][0]
    store.add_conclusion('The user prefers online software.', 'alpha', metadata={'contradicts': [original['id']]})
    duplicate = store.add_conclusion(original['content'], 'alpha', certainty='explicit',
                                     premises=[{'type': 'message', 'id': message['id']}])
    assert json.loads(duplicate['metadata'])['review_required']
    assert not store.reason_context('local', 'alpha')['what_we_know']
