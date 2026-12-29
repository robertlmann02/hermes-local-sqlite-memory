"""Transfer invariants across preview, apply and a subsequent backup."""
import hashlib
import json
import sqlite3
from contextlib import closing

import pytest

from mann_memory import AccessPolicy, LocalSQLiteMemoryProvider, _Store


@pytest.mark.parametrize('same_id', [False, True])
def test_protected_evidence_cannot_be_removed_or_overwritten(tmp_path, same_id):
    policy = AccessPolicy(namespace='alpha', transfer_root=tmp_path)
    target = _Store(tmp_path / 'target.db')
    source = _Store(tmp_path / 'source.db')
    fact = target.add_memory('Switch is green.', 'alpha')
    target.add_conclusion(fact['content'], 'alpha', premises=[
        {'type': 'memory', 'id': fact['id'], 'quote': fact['content']}])
    target.update_memory(fact['id'], status='archived')
    new = source.add_memory('Switch is red.', 'alpha')
    if same_id:
        with source._connect() as db:
            db.execute('UPDATE memories SET id=? WHERE id=?', (fact['id'], new['id']))
    archive = tmp_path / 'snapshot'
    source.backup_sqlite(archive, policy=policy)
    for preview in (True, False):
        with pytest.raises(ValueError, match='protected'):
            target.restore_sqlite(archive, policy=policy, dry_run=preview)
        assert target.get_memory(fact['id'])['content'] == fact['content']
    target.backup_sqlite(tmp_path / 'after', namespace='alpha')
    copy = _Store(tmp_path / 'copy.db')
    copy.restore_sqlite(tmp_path / 'after', namespace='alpha')
    copy.backup_sqlite(tmp_path / 'again', namespace='alpha')


@pytest.mark.parametrize('admin', [True, False])
def test_filtered_bundle_excludes_retired_conversation_and_derivatives(tmp_path, admin):
    policy = AccessPolicy(namespace='alpha', transfer_root=tmp_path, trusted_admin=admin)
    provider = LocalSQLiteMemoryProvider({'namespace': 'alpha', 'db_path': str(tmp_path / 'in.db'), 'auto_dream': False})
    provider.initialize('sample', hermes_home=str(tmp_path))
    provider.sync_turn('I prefer documented local software.', 'Noted.', turn_author={'id': 'alice', 'is_bot': False})
    store = _Store(tmp_path / 'in.db')
    claim, = store.extract_conclusions('alpha')['conclusions']
    store.build_representation('alpha')
    store.update_conclusion_status(claim['id'], 'deleted')
    store.add_memory('Copper marker.', 'alpha')
    bundle = tmp_path / 'bundle'
    store.export_backup(bundle, namespace='alpha', include_archived=False, policy=policy)
    for suffix in ('jsonl', 'sqlite3'):
        path = bundle / f'memory.{suffix}'
        assert b'documented' not in path.read_bytes()
        restored = _Store(tmp_path / f'{suffix}.db')
        if suffix == 'jsonl':
            restored.import_jsonl(path, namespace='alpha', dry_run=False, policy=policy)
        else:
            restored.restore_sqlite(path, namespace='alpha', policy=policy)
        assert restored.search_memories('Copper', 'alpha')
        assert not restored.search_messages('documented', 'alpha')
        assert not restored.search_turns('documented', 'alpha')


def test_invalid_target_evidence_blocks_preview_and_no_partial_bundle(tmp_path):
    archive = tmp_path / 'healthy'
    _Store(tmp_path / 'source.db').backup_sqlite(archive, namespace='alpha')
    target = _Store(tmp_path / 'target.db')
    fact = target.add_memory('Switch is green.', 'alpha')
    target.add_conclusion(fact['content'], 'alpha', premises=[
        {'type': 'memory', 'id': fact['id'], 'quote': fact['content']}])
    with target._connect() as db:
        db.execute("UPDATE memories SET content='Changed without updating citations.'")
    for preview in (True, False):
        with pytest.raises(ValueError, match='invalid evidence quote'):
            target.restore_sqlite(archive, namespace='alpha', dry_run=preview)
        assert target.get_memory(fact['id'])
        assert not list(tmp_path.glob('pre-restore-*'))
    with pytest.raises(ValueError, match='invalid evidence quote'):
        target.export_backup(tmp_path / 'bundle', namespace='alpha')
    assert not (tmp_path / 'bundle').exists()
    assert not list(tmp_path.glob('.bundle-*'))


def test_legacy_filtered_conversations_require_reexport(tmp_path):
    source = _Store(tmp_path / 'source.db')
    source.add_message('Legacy conversation.', namespace='alpha', role='user')
    bundle = tmp_path / 'legacy'
    source.export_backup(bundle, namespace='alpha', include_archived=False)
    # Reconstruct the old filtered manifest, which gives no indication whether
    # the writer removed copies of retired claims. Keep valid checksums.
    path = tmp_path / 'old.jsonl'
    header, rows = (bundle / 'memory.jsonl').read_text().split('\n', 1)
    manifest = json.loads(header)
    manifest.pop('retirement_filtered', None)
    path.write_text(json.dumps(manifest) + '\n' + rows)
    snapshot = tmp_path / 'old.db'
    snapshot.write_bytes((bundle / 'memory.sqlite3').read_bytes())
    with closing(sqlite3.connect(snapshot)) as db:
        manifest = json.loads(db.execute('SELECT manifest FROM mann_memory_portability_manifest').fetchone()[0])
        manifest.pop('retirement_filtered', None)
        manifest.pop('manifest_sha256')
        manifest['manifest_sha256'] = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
        db.execute('UPDATE mann_memory_portability_manifest SET manifest=?', (json.dumps(manifest),))
        db.commit()
    target = _Store(tmp_path / 'target.db')
    for dry_run in (True, False):
        with pytest.raises(ValueError, match='legacy active-only'):
            target.import_jsonl(path, namespace='alpha', dry_run=dry_run)
        with pytest.raises(ValueError, match='legacy active-only'):
            target.restore_sqlite(snapshot, namespace='alpha', dry_run=dry_run)
        assert not target.search_messages('Legacy', 'alpha')
