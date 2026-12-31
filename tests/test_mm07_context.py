"""Attribution survives approval and all prompt renderers."""
import json

import pytest

from mann_memory import LocalSQLiteMemoryProvider


PAIRS = (('speaker-a', 'Paris'), ('speaker-b', 'London'))


def provider_for(tmp_path, **config):
    return LocalSQLiteMemoryProvider(dict(db_path=str(tmp_path / 'context.db'),
                                          namespace='room', auto_dream=False, **config))


def populate(provider):
    store = provider._store
    for handle, city in PAIRS:
        text = f'My hometown is {city}.'
        provider.sync_turn(text, '', session_id='sample', turn_author={'id': handle, 'is_bot': False})
        message, = store.search_messages(city, 'room')
        proposal = store.add_proposal(text, 'room', 'fact', text, metadata={
            'certainty': 'explicit', 'premises': [{'type': 'message', 'id': message['id']}],
        })
        approved = store.review_proposal(proposal['id'], 'approve')
        assert not json.loads(approved['memory']['metadata'])['review_required']
    store.add_memory('The hometown directory is public.', 'room')


@pytest.fixture
def provider(tmp_path):
    instance = provider_for(tmp_path)
    instance.initialize('sample', hermes_home=str(tmp_path))
    populate(instance)
    return instance


def check(text, pairs=PAIRS):
    for handle, city in pairs:
        assert text.count(city) == 1, text
        assert f'[Speaker: "{handle}"] My hometown is {city}.' in text


def unpack(text):
    return json.loads(text.splitlines()[1])['memory_data']


def test_known_once_per_speaker(provider):
    ctx = provider._store.reason_context('hometown', 'room')
    check('\n'.join(ctx['what_we_know']))
    assert len(ctx['ranked_context']) == 2


def test_context_tool(provider):
    result = json.loads(provider.handle_tool_call('mann_memory_context', {'query': 'hometown'}))
    check(unpack(result['context']))
    for row in result['memories']:
        for handle, city in PAIRS:
            if city in row['content']:
                assert row['attribution']['author_ids'] == [handle]


def test_prefetch_narrow_query(provider):
    check(unpack(provider.prefetch('Paris')), PAIRS[:1])


def test_unresolved_personal_claim_cannot_borrow_a_speaker(provider):
    provider._store.add_memory('My hometown is Madrid.', 'room', metadata={
        'attribution': {'author_ids': ['speaker-a']},
    })
    for text in (provider.prefetch('hometown'),
                 provider.handle_tool_call('mann_memory_context', {'query': 'hometown'}),
                 json.dumps(provider._store.reason_context('hometown', 'room')['what_we_know'])):
        assert 'Madrid' not in text


def test_real_manager_context(tmp_path, monkeypatch):
    monkeypatch.setenv('HERMES_HOME', str(tmp_path))
    manager = pytest.importorskip('agent.memory_manager').MemoryManager()
    instance = provider_for(tmp_path)
    manager.add_provider(instance)
    manager.initialize_all('sample', hermes_home=str(tmp_path))
    populate(instance)
    check(unpack(manager.prefetch_all('hometown', session_id='sample')))
    result = json.loads(manager.handle_tool_call('mann_memory_context', {'query': 'hometown'}))
    check(unpack(result['context']))


def test_read_only_fact_grant_does_not_reveal_speakers(provider, tmp_path):
    reader = provider_for(tmp_path, read_only_namespaces=['room'])
    reader.initialize('viewer', hermes_home=str(tmp_path))
    for text in (reader.prefetch('hometown'),
                 reader.handle_tool_call('mann_memory_context', {'query': 'hometown'}),
                 json.dumps(reader._store.reason_context('hometown', 'room'))):
        assert 'directory' in text
        assert not any(token in text for token in ('Paris', 'London', 'speaker-', 'premises', 'msg_'))