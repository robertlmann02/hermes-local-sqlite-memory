"""Evidence retirement, rollback snapshots and approval failure boundaries."""
import sqlite3

import pytest

from mann_memory import _Store


def cited(store):
    fact = store.add_memory('The switch is green.', 'alpha')
    refs = [{'type': 'memory', 'id': fact['id'], 'quote': fact['content']}]
    claim = store.add_conclusion(fact['content'], 'alpha', certainty='explicit', premises=refs)
    return fact, claim, refs


@pytest.mark.parametrize('status', ['archived', 'deleted', 'superseded'])
def test_historical_edit_and_rollback(tmp_path, status):
    store = _Store(tmp_path / 'current.db')
    fact, claim, refs = cited(store)
    proposal = store.add_proposal(fact['content'], 'alpha', 'fact', fact['content'], metadata={'premises': refs})
    if status == 'superseded':
        store.add_conclusion('The switch is white.', 'alpha', supersedes=claim['id'])
    else:
        store.update_conclusion_status(claim['id'], status)
    store.update_memory(fact['id'], content='The switch is red.')
    with pytest.raises(ValueError):
        store.review_proposal(proposal['id'], 'approve')
    store.export_backup(tmp_path / 'bundle', namespace='alpha')
    dst = _Store(tmp_path / 'target.db')
    dst.add_memory('Original copper marker.', 'alpha')
    path = tmp_path / 'bundle' / 'memory.sqlite3'
    dst.restore_sqlite(path, namespace='alpha', dry_run=True)
    assert dst.search_memories('copper', 'alpha')
    result = dst.restore_sqlite(path, namespace='alpha')
    assert dst.search_memories('red', 'alpha') and not dst.search_conclusions('green', 'alpha')
    assert not dst.search_memories('copper', 'alpha')
    dst.backup_sqlite(tmp_path / 'again', namespace='alpha')
    dst.restore_sqlite(result['pre_restore_backup'], namespace='alpha')
    assert dst.search_memories('copper', 'alpha') and not dst.search_memories('red', 'alpha')
    dst.export_backup(tmp_path / 'after-rollback', namespace='alpha')


@pytest.mark.parametrize('forget', ['archived', 'deleted'])
def test_only_automatic_proof_retirement_allows_search(tmp_path, forget):
    store = _Store(tmp_path / 'edits.db')
    fact, claim, _ = cited(store)
    store.update_memory(fact['id'], content='The switch is red.')
    store.update_memory(fact['id'], content=fact['content'])
    assert store.search_memories('green', 'alpha')
    assert not store.reason_context('green', 'alpha')['what_we_know']
    assert not store.search_conclusions('green', 'alpha')
    store.update_conclusion_status(claim['id'], forget)
    assert not store.search_memories('green', 'alpha')


@pytest.mark.parametrize('failure', ["RAISE(ABORT, 'write failed')", 'RAISE(IGNORE)'])
def test_final_status_failure_undoes_all_indexes(tmp_path, failure):
    store = _Store(tmp_path / 'review.db')
    proposal = store.add_proposal('Copper marker.', 'alpha', 'fact', 'manual')
    with store._connect() as conn:
        conn.execute(f'CREATE TRIGGER fail BEFORE UPDATE OF status ON review_queue BEGIN SELECT {failure}; END')
    with pytest.raises((sqlite3.IntegrityError, ValueError)):
        store.review_proposal(proposal['id'], 'approve')
    with store._connect() as conn:
        assert conn.execute('SELECT status FROM review_queue').fetchone()[0] == 'pending'
        for table in ('memories', 'memories_fts', 'conclusions', 'conclusions_fts'):
            assert not conn.execute(f'SELECT 1 FROM {table}').fetchone()
        conn.execute('DROP TRIGGER fail')
    store.review_proposal(proposal['id'], 'approve')
    with pytest.raises(ValueError):
        store.review_proposal(proposal['id'], 'approve')
    with store._connect() as conn:
        for table in ('memories', 'memories_fts', 'conclusions', 'conclusions_fts'):
            assert conn.execute(f'SELECT count(*) FROM {table}').fetchone()[0] == 1
