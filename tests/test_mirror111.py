import sqlite3

from mann_memory import LocalSQLiteMemoryProvider


def test_mirror_exact_identity_and_retries(tmp_path):
    db = tmp_path / 'memory.db'
    p = LocalSQLiteMemoryProvider({'namespace': 'alpha', 'db_path': str(db)})
    p.initialize('first', hermes_home=str(tmp_path))
    old = 'Example label is orange.'
    for target in ('memory', 'user', 'user'):
        p.on_memory_write('add', target, old)
    p.on_memory_write('remove', 'user', '', {'old_text': 'orange'})
    assert len(p._store.search_memories('orange', 'alpha')) == 2
    p.on_memory_write('replace', 'user', 'Example label is blue.', {'previous_content': old})
    assert [r['memory_type'] for r in p._store.search_memories('orange', 'alpha')] == ['fact']
    assert 'blue' in p.prefetch('Example')
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT count(*) FROM memories WHERE status='archived'").fetchone()[0] == 1
        assert not conn.execute("SELECT 1 FROM memories WHERE content LIKE '%blue%' AND metadata LIKE '%orange%'").fetchone()
    p.on_memory_write('remove', 'user', '', {'previous_content': 'Example label is blue.'})
    assert 'blue' not in p.prefetch('Example')


def test_individual_capability_contracts_required():
    from benchmarks import intelligence_baseline
    report = intelligence_baseline.run()['mann_memory']
    assert report['counts']['passed'] == len(intelligence_baseline.PROBES) == 9
    assert report['counts']['failed'] == report['counts']['error'] == 0
