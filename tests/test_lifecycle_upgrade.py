"""Replay and mirror contracts, with optional archived-provider/native probes."""
import hashlib
import json
import os
import subprocess
import sys

import pytest

from mann_memory import LocalSQLiteMemoryProvider


TEXT = 'I prefer carefully documented local software.'
LABEL = 'The Skylark label is orange.'
VOICE = ('[Voice input — respond concisely and conversationally, '
         '2-3 sentences max. No code blocks or markdown.] ')


def provider(root, platform='chat', namespace='alpha', session='sample'):
    p = LocalSQLiteMemoryProvider({'namespace': namespace})
    p.initialize(session, hermes_home=str(root), platform=platform)
    return p


def send(p, content=TEXT, speaker='alice', **ids):
    p.sync_turn(TEXT, 'OK', messages=[dict(role='user', content=content, **ids)],
                turn_author={'id': speaker})


def count(p):
    with p._store._target._connect() as conn:
        return conn.execute('SELECT count(*) FROM turns WHERE namespace=?', (p._namespace,)).fetchone()[0]


@pytest.mark.parametrize('field', ['platform_message_id', 'message_uid'])
def test_native_content_retries(tmp_path, field):
    if os.environ.get('MANN_TEST_NATIVE'):
        from agent.memory_manager import MemoryManager
        p = LocalSQLiteMemoryProvider({'namespace': 'alpha', 'db_path': str(tmp_path / 'sync.db')})
        manager = MemoryManager()
        manager.add_provider(p)
        manager.initialize_all('sample', platform='chat')
        sync = manager.sync_all
    else:
        p = provider(tmp_path)
        sync = p.sync_turn
    block = {'type': 'text', 'text': TEXT}
    for i, content in enumerate((TEXT, [block], [{'type': 'image_url'}, block], VOICE + TEXT)):
        item = {'role': 'user', 'content': content, 'id': i, field: 'A1'}
        sync(TEXT, 'OK', messages=[item], turn_author={'id': 'alice'})
    if os.environ.get('MANN_TEST_NATIVE'):
        assert manager.flush_pending(timeout=10)
        manager.shutdown_all()
        p = LocalSQLiteMemoryProvider({'namespace': 'alpha', 'db_path': str(tmp_path / 'sync.db')})
        p.initialize('sample', hermes_home=str(tmp_path), platform='chat')
    assert count(p) == 1
    send(p, **{field: 'A2'})
    send(p)
    send(p)
    assert count(p) == 4


def test_upgrade_receipt(tmp_path):
    old = os.environ.get('MANN_TEST_111')
    if old:
        subprocess.run([sys.executable, '-c', '''
import os
from mann_memory import LocalSQLiteMemoryProvider
p = LocalSQLiteMemoryProvider({'namespace': 'alpha'})
p.initialize('sample', hermes_home=os.environ['HERMES_HOME'], platform='chat')
text = 'I prefer carefully documented local software.'
p.sync_turn(text, 'OK', messages=[dict(role='user', content=text, event_id='A1')], turn_author={'id':'alice'})
db = p._store._target
claim, = db.extract_conclusions('alpha')['conclusions']
db.update_conclusion_status(claim['id'], 'deleted')
p.on_memory_write('add', 'user', 'The Skylark label is orange.  ')
'''], cwd=old, env=dict(os.environ, HERMES_HOME=str(tmp_path)), check=True)
    else:
        # 1.1.1's receipt did not include a platform, even on chat.
        p = provider(tmp_path, platform='')
        send(p, event_id='A1')
        db = p._store._target
        with db._connect() as conn:
            conn.execute("UPDATE turns SET metadata=json_remove(metadata,'$.sync_version')")
        claim, = db.extract_conclusions('alpha')['conclusions']
        db.update_conclusion_status(claim['id'], 'deleted')
    p = provider(tmp_path)
    assert not p._store._target.search_messages('documented', 'alpha')
    assert not p._store._target.search_turns('documented', 'alpha')
    send(p, event_id='A1')
    db = p._store._target
    assert not db.search_messages('documented', 'alpha')
    assert not db.search_turns('documented', 'alpha')
    assert count(p) == 1
    send(provider(tmp_path, platform='other'), event_id='A1')
    send(provider(tmp_path, session='other'), event_id='A1')
    send(p, speaker='bob', event_id='A1')
    other = provider(tmp_path, namespace='other')
    send(other, event_id='A1')
    assert count(p) == 4 and count(other) == 1
    if not old:
        db.add_memory(LABEL, 'alpha', 'preference', source='builtin_memory', metadata={
            'mirror_target': 'user', 'mirror_digest': hashlib.sha256((LABEL + '  ').encode()).hexdigest()})
    assert 'orange' in p.prefetch('Skylark')
    p.on_memory_write('remove', 'user', '', {'previous_content': LABEL})
    assert not p.prefetch('Skylark')
    row, = db.search_memories('Skylark', 'alpha')
    assert row['status'] == 'active' and json.loads(row['metadata'])['mirror_pending']
    p.on_memory_write('add', 'user', LABEL)
    assert 'orange' in p.prefetch('Skylark')
    p.on_memory_write('remove', 'user', '', {'previous_content': LABEL})
    assert not p.prefetch('Skylark')


@pytest.mark.parametrize('conflict', ['import', 'different-content', 'duplicate', 'modern-unscoped'])
def test_ambiguous_or_ineligible_legacy_receipt_is_not_claimed(tmp_path, conflict):
    p = provider(tmp_path, platform='')
    send(p, event_id='A1')
    with p._store._target._connect() as conn:
        if conflict != 'modern-unscoped':
            conn.execute("UPDATE turns SET metadata=json_remove(metadata,'$.sync_version')")
        if conflict == 'import':
            conn.execute("UPDATE turns SET metadata=json_set(metadata,'$.provenance.origin','imported')")
        elif conflict == 'different-content':
            conn.execute("UPDATE turns SET user_content='Different message'")
        elif conflict == 'duplicate':
            conn.execute('''INSERT INTO turns (id,namespace,session_id,user_content,assistant_content,created_at,metadata)
                            SELECT 'second',namespace,session_id,user_content,assistant_content,created_at,metadata FROM turns''')
        before = conn.execute('SELECT id, metadata FROM turns').fetchall()
    current = provider(tmp_path)
    send(current, event_id='A1')
    send(current, event_id='A1')
    assert count(current) == len(before) + 1
    with current._store._target._connect() as conn:
        after = dict(conn.execute('SELECT id, metadata FROM turns'))
    assert all(after[rid] == meta for rid, meta in before)


@pytest.mark.parametrize('newline', ['\n', '\r\n', '\r'])
def test_mirror_disk_roundtrip(tmp_path, newline, monkeypatch):
    p = provider(tmp_path)
    text = LABEL + newline + 'This is permanent.'
    if os.environ.get('MANN_TEST_NATIVE'):
        from agent.memory_manager import MemoryManager
        from tools.memory_tool import MemoryStore, memory_tool
        monkeypatch.setattr('tools.memory_tool.get_memory_dir', lambda: tmp_path)
        manager = MemoryManager()
        manager.add_provider(p)

        def write(action, **args):
            store = MemoryStore()
            store.load_from_disk()
            args.update(action=action, target='user')
            result = memory_tool(store=store, **args)
            assert json.loads(result)['success'], result
            manager.notify_memory_tool_write(result, args)
    else:
        def write(action, **args):
            before = LABEL + '\nThis is permanent.'
            after = before.replace('orange', 'blue')
            if action == 'add':
                p.on_memory_write(action, 'user', args['content'])
            elif action == 'patch':
                p.on_memory_write('replace', 'user', after, {'previous_content': before})
            else:
                p.on_memory_write(action, 'user', '', {'previous_content': after})

    write('add', content=text)
    assert 'orange' in p.prefetch('Skylark')
    write('patch', old_text='orange', new_text='blue')
    rendered = p.prefetch('Skylark')
    write('remove', old_text='blue')
    if os.environ.get('MANN_TEST_NATIVE'):
        persisted = MemoryStore()
        persisted.load_from_disk()
        assert not persisted.user_entries
    assert 'blue' in rendered and 'orange' not in rendered
    assert not p.prefetch('Skylark')


@pytest.mark.parametrize('structured', [False, True])
def test_identical_delivery(tmp_path, structured):
    p = provider(tmp_path)
    content = [{'type': 'text', 'text': TEXT}] if structured else TEXT
    for _ in range(2):
        send(p, content, platform_message_id='event-123')
    assert count(p) == 1