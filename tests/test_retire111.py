"""Ordinary recall must scale without discarding logical tombstones."""
import pytest

from test_evidence_integrity import message, store


def test_large_history_preserves_oldest_block_and_live_evidence(store):
    source = message(store)
    old = store.extract_conclusions('alpha')['conclusions'][0]
    store.update_conclusion_status(old['id'], 'deleted')
    live = message(store, 'I prefer chartreuse project folders.')
    with store._connect() as conn:
        conn.executemany("INSERT INTO memories(id,namespace,memory_type,content,source,status,created_at,updated_at) "
                         "VALUES(?, 'alpha','fact',?,'synthetic','archived','2099','2099')",
                         [(f'old{i}', f'Archived sample {i}') for i in range(1100)])
    assert store.extract_conclusions('alpha')['created_conclusions'] == 1
    assert [m['id'] for m in store.search_messages('', 'alpha')] == [live['id']]
    assert source['id'] != live['id']
    assert store.reason_context('chartreuse', 'alpha')['what_we_know']
    assert not store.search_conclusions('documented', 'alpha')


def test_duplicate_survivor_and_explicit_forget_are_distinct(store):
    text = 'Project sapphire uses local storage.'
    for _ in range(2):
        store.add_memory(text, 'alpha')
    assert store.cleanup_memory_hygiene('alpha', dry_run=False)['archived_memories'] == 1
    survivor, = store.search_memories('sapphire', 'alpha')
    store.update_memory(survivor['id'], status='deleted')
    store.add_memory(text.upper(), 'alpha')
    assert not store.search_memories('sapphire', 'alpha')


@pytest.mark.parametrize('linked', [False, True])
@pytest.mark.parametrize('premise', ['message', 'turn'])
def test_retired_sync_evidence_hides_both_forms_only_in_its_session(store, linked, premise):
    from mann_memory.security import trusted_runtime_author
    text = 'I prefer carefully documented local software.'
    turns, messages = [], []
    for session in ('private', 'unrelated'):
        with trusted_runtime_author({'id': 'alice', 'is_bot': False}):
            turn = store.add_turn(text, 'Acknowledged.', 'alpha', session)
            meta = {'source': 'sync_turn'}
            if linked:
                meta['turn_id'] = turn['id']
            msg = store.add_message(text, 'alpha', session, metadata=meta)
            turns.append(turn['id'])
            messages.append(msg['id'])
    rid = messages[0] if premise == 'message' else turns[0]
    claim = store.add_conclusion('The user prefers carefully documented local software.', 'alpha',
                                 certainty='explicit', premises=[{'type': premise, 'id': rid}])
    store.update_conclusion_status(claim['id'], 'deleted')
    result = store.reason_context('documented', 'alpha')
    assert [r['id'] for r in result['turns']] == turns[1:]
    assert [r['id'] for r in result['messages']] == messages[1:]


def test_retirement_index_is_committed_before_read_only_recall(store):
    item = store.add_memory('A synthetic amber marker.', 'alpha')
    store.update_memory(item['id'], status='archived')
    with store._connect() as conn:
        assert not conn.execute('SELECT 1 FROM retirement_pending').fetchone()
        assert conn.execute('SELECT rid FROM retirement_keys').fetchone()[0] == item['id']
        plan = conn.execute('EXPLAIN QUERY PLAN SELECT 1 FROM retirement_keys '
                            'WHERE namespace=? AND kind=? AND value=? LIMIT 1', ('alpha', 'text', 'x'))
        assert any('idx_retirement_lookup' in r[3] for r in plan)
    store.update_memory(item['id'], status='active')
    assert store.search_memories('amber', 'alpha')[0]['id'] == item['id']
