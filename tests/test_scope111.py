import json
import sqlite3
from contextlib import closing

import pytest

from mann_memory import _Store, LocalSQLiteMemoryProvider
from mann_memory.cli import main


def test_foreign_turn_link_is_not_recoverable(tmp_path):
    s = _Store(tmp_path / 'source')
    t = s.add_turn('example', '', 'beta', 'sample')
    s.add_message('example', 'alpha', metadata={'turn_id': t['id']})
    with pytest.raises(ValueError, match='reference'):
        s.backup_sqlite(str(tmp_path / 'archive'), namespace='alpha')


def test_provider_consolidation_bundle_rehearsal(tmp_path):
    p = LocalSQLiteMemoryProvider({'namespace': 'alpha', 'db_path': str(tmp_path / 'source')})
    p.initialize('fixture', hermes_home=str(tmp_path))
    p.sync_turn('I prefer carefully documented local software.', 'Thanks',
                turn_author={'id': 'alice', 'is_bot': False})
    p.on_session_end([])
    source = _Store(tmp_path / 'source')
    assert source.search_conclusions('local', 'alpha')
    source.export_backup(str(tmp_path / 'bundle'), namespace='alpha')
    target = _Store(tmp_path / 'target')
    original = target.add_memory('original marker', 'alpha')
    result = target.restore_sqlite(str(tmp_path / 'bundle/memory.sqlite3'), namespace='alpha')
    assert target.search_turns('local', 'alpha') and target.database_integrity()['ok']
    assert not target.get_memory(original['id'])
    target.restore_sqlite(result['pre_restore_backup'], namespace='alpha')
    assert target.search_memories('original', 'alpha')[0]['id'] == original['id']
    assert not target.search_turns('local', 'alpha') and target.database_integrity()['ok']


def test_cli_replacement_preview_and_apply(tmp_path, capsys):
    source = _Store(tmp_path / 'src')
    fact = source.add_memory('alpha telescope', 'alpha')
    source.add_memory('private beta', 'beta')
    target = _Store(tmp_path / 'dst')
    old = target.add_memory('old alpha', 'alpha')
    kept = target.add_memory('beta microscope', 'beta')
    archive = tmp_path / 'snapshot'

    def run(db, action, *args):
        assert main(['--admin', '--home', str(tmp_path), '--database', str(db.db_path),
                     'portability', action, str(archive), *args]) == 0
        return json.loads(capsys.readouterr().out)

    run(source, 'backup-sqlite', '--namespace', 'alpha')
    with closing(sqlite3.connect(archive.as_uri() + '?immutable=1', uri=True)) as conn:
        assert conn.execute('SELECT namespace FROM memories_fts').fetchall() == [('alpha',)]
    preview = run(target, 'restore-sqlite', '--namespace', 'alpha')['restore']
    assert preview['affected_namespaces'] == ['alpha']
    assert preview['row_counts'] == {'alpha': {'existing': 1, 'incoming': 1, 'replaced': 1}}
    assert preview['dry_run'] and not preview['applied_logically']
    assert not list(tmp_path.glob('pre-restore-*'))
    assert target.get_memory(old['id']) and not target.get_memory(fact['id'])
    run(target, 'restore-sqlite', '--namespace', 'alpha', '--apply')
    assert not target.get_memory(old['id']) and target.get_memory(fact['id'])
    assert target.search_memories('microscope', 'beta')[0]['id'] == kept['id']


def test_admin_history_is_preserved_but_not_indexed(tmp_path):
    source = _Store(tmp_path / 'src')
    fact = source.add_memory('alpha telescope', 'alpha')
    claim = source.add_conclusion('alpha telescope', 'alpha', premises=[
        {'type': 'memory', 'id': fact['id'], 'quote': 'telescope'}])
    source.update_memory(fact['id'], status='archived')
    path = str(tmp_path / 'export')
    source.export_jsonl(path)
    target = _Store(tmp_path / 'dst')
    target.import_jsonl(path, dry_run=False)
    with target._connect() as con:
        row = con.execute('SELECT * FROM conclusions WHERE id=?', (claim['id'],)).fetchone()
        assert row['status'] == 'archived'
        assert json.loads(row['metadata'])['premises'][0]['id'] == fact['id']
        assert not con.execute('SELECT * FROM conclusions_fts').fetchall()


def test_explicit_full_and_manifest_consistency(tmp_path):
    src = _Store(tmp_path / 'src')
    src.add_memory('alpha telescope', 'alpha')
    dst = _Store(tmp_path / 'dst')
    old = dst.add_memory('beta microscope', 'beta')
    bundle = tmp_path / 'bundle'
    src.export_backup(str(bundle), full=True)
    archive = str(bundle / 'memory.sqlite3')
    with pytest.raises(PermissionError):
        dst.restore_sqlite(archive)
    with pytest.raises(PermissionError):
        dst.restore_sqlite(archive, namespace='alpha')
    assert dst.restore_sqlite(archive, full=True, dry_run=True)['affected_namespaces'] == ['alpha', 'beta', 'default']
    manifest = bundle / 'manifest.json'
    original = manifest.read_text()
    manifest.write_text(json.dumps({**json.loads(original), 'namespace': 'alpha'}))
    with pytest.raises(PermissionError):
        dst.restore_sqlite(archive, full=True)
    assert dst.get_memory(old['id'])
    manifest.write_text(original)
    dst.restore_sqlite(archive, full=True)
    assert not dst.get_memory(old['id'])


@pytest.mark.parametrize('fault', ['dangling', 'quote', 'foreign', 'fts'])
def test_unrecoverable_archives_fail_before_publication(tmp_path, fault):
    src = _Store(tmp_path / 'src')
    fact = src.add_memory('alpha telescope', 'alpha')
    claim = src.add_conclusion('alpha telescope', 'alpha', premises=[{'type': 'memory', 'id': fact['id']}])
    src.update_memory(fact['id'], status='archived')
    with src._connect() as conn:
        if fault == 'fts':
            conn.execute("UPDATE conclusions_fts SET content='altered'")
        elif fault == 'foreign':
            conn.execute("UPDATE memories SET namespace='beta'")
        else:
            meta = json.loads(claim['metadata'])
            meta['premises'][0]['id' if fault == 'dangling' else 'quote'] = 'nonexistent'
            conn.execute('UPDATE conclusions SET metadata=?', (json.dumps(meta),))
    output = tmp_path / 'backup'
    with pytest.raises(ValueError):
        src.backup_sqlite(str(output), physical=fault == 'fts')
    assert not output.exists()


def test_scope_cannot_be_widened_by_flag_or_manifest_edit(tmp_path):
    source = _Store(tmp_path / 'src')
    source.add_memory('alpha telescope', 'alpha')
    target = _Store(tmp_path / 'dst')
    beta = target.add_memory('beta microscope', 'beta')
    archive = tmp_path / 'snapshot'
    source.backup_sqlite(str(archive), namespace='alpha')
    for options in ({}, {'namespace': 'beta'}, {'full': True}, {'physical': True}):
        with pytest.raises((ValueError, PermissionError)):
            target.restore_sqlite(str(archive), **options)
    with closing(sqlite3.connect(archive)) as conn, conn:
        manifest = json.loads(conn.execute('SELECT manifest FROM mann_memory_portability_manifest').fetchone()[0])
        manifest['namespace'] = None
        conn.execute('UPDATE mann_memory_portability_manifest SET manifest=?', (json.dumps(manifest),))
    with pytest.raises((ValueError, PermissionError)):
        target.restore_sqlite(str(archive), full=True)
    assert target.get_memory(beta['id'])
    assert not list(tmp_path.glob('pre-restore-*'))


def test_provider_scope_and_full_confirmation(tmp_path):
    source = _Store(tmp_path / 'src')
    source.add_memory('alpha telescope', 'alpha')
    source.add_memory('beta microscope', 'beta')
    provider = LocalSQLiteMemoryProvider({'access_mode': 'administrator', 'namespace': 'alpha', 'db_path': str(source.db_path)})
    provider.initialize('fixture', hermes_home=str(tmp_path))

    def call(action, name, **options):
        return json.loads(provider.handle_tool_call('mann_memory_portability', {
            'action': action, 'path': str(tmp_path / name), **options}))

    assert call('backup_sqlite', 'scoped')['backup']['table_counts']['memories'] == 1
    assert call('backup_sqlite', 'full', full=True)['backup']['table_counts']['memories'] == 2
    for options in ({'full': True, 'namespace': 'alpha'}, {'full': 'true'}, {'namespace': ''}):
        assert not call('backup_sqlite', 'invalid', **options)['success']
    assert not call('restore_sqlite', 'full', dry_run=False)['success']
    assert not call('restore_sqlite', 'scoped', full=True, dry_run=False)['success']
    assert call('restore_sqlite', 'full', full=True)['restore']['dry_run']
    assert call('restore_sqlite', 'full', full=True, dry_run=False)['restore']['applied_logically']
    ordinary = LocalSQLiteMemoryProvider({'namespace': 'alpha', 'db_path': str(source.db_path), 'portability_root': str(tmp_path)})
    ordinary.initialize('fixture', hermes_home=str(tmp_path))
    provider = ordinary
    assert not call('backup_sqlite', 'invalid', full=True)['success']
    assert not call('restore_sqlite', 'full', full=True, dry_run=False)['success']


def test_admin_scoped_rollback_and_foreign_reference(tmp_path, monkeypatch):
    store = _Store(tmp_path / 'live')
    store.add_memory('alpha telescope', 'alpha')
    path = str(tmp_path / 'archive')
    store.backup_sqlite(path, namespace='alpha')
    old = store.add_memory('newer item', 'alpha')
    beta = store.add_memory('foreign item', 'beta')
    with store._connect() as conn:
        baseline = list(conn.execute('SELECT rowid,* FROM memories_fts ORDER BY rowid'))
    original = store._rebuild_transfer_fts

    def fail(conn, namespace):
        original(conn, namespace)
        raise RuntimeError('after rebuild')

    monkeypatch.setattr(store, '_rebuild_transfer_fts', fail)
    with pytest.raises(RuntimeError, match='after rebuild'):
        store.restore_sqlite(path, namespace='alpha')
    assert store.get_memory(old['id'])
    with store._connect() as conn:
        assert baseline == list(conn.execute('SELECT rowid,* FROM memories_fts ORDER BY rowid'))
        conn.execute('UPDATE memories SET metadata=? WHERE id=?', (json.dumps({'memory_id': old['id']}), beta['id']))
    for dry_run in (True, False):
        with pytest.raises(ValueError, match='foreign references'):
            store.restore_sqlite(path, namespace='alpha', dry_run=dry_run)
