"""Run with MANN_LEGACY_SOURCE pointing at an extracted 72e83b2 for real 1.1.1 writers."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from contextlib import closing

import pytest

from mann_memory import _Store
from mann_memory.cli import main


WRITER = '''
import sys
from pathlib import Path
import mann_memory
assert Path(mann_memory.__file__).resolve().parent.parent == Path.cwd()
store = mann_memory._Store(Path(sys.argv[1]))
fact = store.add_memory('Private amber marker.', 'alpha')
claim = store.add_conclusion(fact['content'], 'alpha', certainty='explicit',
    premises=[{'type': 'memory', 'id': fact['id'], 'quote': fact['content']}])
store.update_conclusion_status(claim['id'], 'archived')
if sys.argv[2] == 'edited':
    store.update_memory(fact['id'], content='Private copper marker.')
'''


def database(tmp_path, edited=True):
    path = tmp_path / 'source.db'
    old = os.environ.get('MANN_LEGACY_SOURCE')
    subprocess.run([sys.executable, '-B', '-c', WRITER, str(path),
                    'edited' if old and edited else 'healthy'], check=True,
                   cwd=old or Path(__file__).resolve().parents[1])
    if edited and not old:
        # Reproduce the legacy inconsistency when the archived writer is absent.
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE memories SET content='Private copper marker.'")
            db.execute("UPDATE memories_fts SET content='Private copper marker.'")
    return path


def test_legacy_preflight(tmp_path, capsys):
    source = database(tmp_path)
    before = source.read_bytes()
    assert main(['--admin', '--database', str(source), 'legacy-recovery']) == 0
    out = capsys.readouterr().out
    assert 'Private' not in out
    report = json.loads(out)
    assert report['outdated_quotes'] == 1 and report['repairable'] and not report['applied']
    assert source.read_bytes() == before and list(tmp_path.iterdir()) == [source]


@pytest.mark.parametrize('edited', [False, True])
def test_backup_restore(tmp_path, edited):
    from mann_memory.compatibility import legacy_recovery
    source = database(tmp_path, edited)
    before = source.read_bytes()
    with closing(sqlite3.connect(source.as_uri() + '?immutable=1', uri=True)) as db:
        original = json.loads(db.execute('SELECT metadata FROM conclusions').fetchone()[0])
    backup = tmp_path / 'full.db'
    target = _Store(tmp_path / 'target.db')
    if edited:
        with pytest.raises(ValueError, match='invalid evidence quote'):
            target.restore_sqlite(source, physical=True, full=True, dry_run=True)
        assert main(['--admin', '--database', str(source), 'legacy-recovery', '--apply',
                     '--output', str(backup)]) == 0
        assert backup.stat().st_mode & 0o777 == 0o600
    else:
        report = legacy_recovery(source, admin=True)
        assert not report['blocked'] and not report['outdated_quotes']
        target.restore_sqlite(source, physical=True, full=True)
        target.backup_sqlite(backup, full=True)
    target.restore_sqlite(backup, full=True, dry_run=True)
    target.restore_sqlite(backup, full=True)
    with target._connect() as db:
        status, metadata = db.execute('SELECT status,metadata FROM conclusions').fetchone()
        meta = json.loads(metadata)
        assert status == 'archived' and meta['review_required']
        assert not db.execute('SELECT 1 FROM conclusions_fts').fetchone()
        assert db.execute('SELECT content FROM memories').fetchone()[0] == (
            'Private copper marker.' if edited else 'Private amber marker.')
        if edited:
            assert meta['recall_blocked'] and not meta['evidence_integrity']['valid']
            audit = meta['legacy_recovery_history'][-1]
            assert audit['changes'][0]['original_premise'] == original['premises'][0]
            assert not meta['premises']
        else:
            assert meta['premises'] == original['premises']
    if edited:
        assert target.search_memories('copper', 'alpha')
    target.backup_sqlite(tmp_path / 'again.db', full=True)
    assert source.read_bytes() == before


@pytest.mark.parametrize('case', ['missing', 'foreign', 'nested'])
def test_invalid_links_block_publication(tmp_path, case):
    from mann_memory.compatibility import legacy_recovery
    source = database(tmp_path)
    with closing(sqlite3.connect(source)) as db, db:
        meta = json.loads(db.execute('SELECT metadata FROM conclusions').fetchone()[0])
        if case == 'nested':
            meta['extra'] = {'message_id': 'missing'}
        elif case == 'foreign':
            db.execute("UPDATE memories SET namespace='beta'")
            db.execute("UPDATE memories_fts SET namespace='beta'")
        else:
            meta['premises'][0]['id'] = 'missing'
        db.execute('UPDATE conclusions SET metadata=?', (json.dumps(meta),))
    output = tmp_path / 'out.db'
    before = source.read_bytes()
    report = legacy_recovery(source, admin=True, apply=True, output=output)
    assert report['blocked'] and report['invalid_references'] and not report['applied']
    assert not output.exists() and source.read_bytes() == before


def test_operator_boundary(tmp_path):
    from mann_memory.compatibility import legacy_recovery
    source = database(tmp_path)
    output = tmp_path / 'out.db'
    args = ['--database', str(source), 'legacy-recovery']
    assert main([*args, '--apply', '--output', str(output)]) != 0
    assert main(['--admin', *args, '--output', str(output)]) != 0
    assert main(['--admin', *args, '--apply']) != 0
    assert not output.exists()
    with pytest.raises(PermissionError):
        legacy_recovery(source, admin='yes', apply=True, output=output)
    output.write_bytes(b'keep')
    assert main(['--admin', *args, '--apply', '--output', str(output)]) != 0
    assert output.read_bytes() == b'keep'
    Path(str(source) + '-wal').touch()
    assert main(['--admin', *args]) != 0
