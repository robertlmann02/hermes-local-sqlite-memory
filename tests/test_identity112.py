"""Authenticated identity, conflict lookup and complete direct statements."""
import json

import pytest

from mann_memory import _Store
from mann_memory.security import trusted_runtime_author


@pytest.fixture
def store(tmp_path):
    return _Store(tmp_path / 'identity.db')


def tell(store, actor, text):
    with trusted_runtime_author({'id': actor, 'is_bot': False}):
        peer = store.upsert_peer(actor, 'alpha')
        message = store.add_message(text, 'alpha', role='user', peer_id=peer['id'])
    return message, store.extract_conclusions('alpha')['conclusions']


@pytest.mark.parametrize(('source', 'expected'), [
    ('My software is Mann Memory 1.1.1.', "The user's software is Mann Memory 1.1.1."),
    ('My software is Ubuntu 24.04.', "The user's software is Ubuntu 24.04."),
    ('My threshold is 12.75.', "The user's threshold is 12.75."),
    ('I use software.docs.test.', 'The user uses software.docs.test.'),
    ('I prefer release 3.14.15!', 'The user prefers release 3.14.15.'),
])
def test_complete_statement(store, source, expected):
    message, (claim,) = tell(store, 'alice', source)
    assert claim['content'] == expected
    meta = json.loads(claim['metadata'])
    assert meta['premises'] == [{'type': 'message', 'id': message['id'], 'quote': source}]
    assert not meta['review_required']


def test_truncated_version_cannot_be_reproved(store):
    msg, _ = tell(store, 'alice', 'My software is Ubuntu 24.04.')
    claim = store.add_conclusion("The user's software is Ubuntu 24.", 'alpha', certainty='explicit',
                                 premises=[{'type': 'message', 'id': msg['id']}])
    assert json.loads(claim['metadata'])['review_required']
    assert not tell(store, 'bob', 'My software is Ubuntu 24.04. I use Windows too.')[1]


def test_shared_attribution_and_peer_limit(store):
    _, (alice,) = tell(store, 'alice', 'My hometown is Paris.')
    _, (bob,) = tell(store, 'bob', 'My hometown is London.')
    with store._connect() as db:
        db.execute("UPDATE conclusions SET created_at='2000' WHERE id=?", (alice['id'],))
    assert alice['peer_id'] and alice['peer_id'] != bob['peer_id']
    card = store.build_representation('alpha', peer_id=alice['peer_id'], limit=1)
    assert 'Paris' in card['content'] and 'London' not in card['content']
    ctx = store.reason_context('hometown', 'alpha')
    assert {tuple(r['attribution']['author_ids']) for r in ctx['ranked_context']} == {('alice',), ('bob',)}
    for lines in (ctx['what_we_know'], store.build_representation('alpha')['content'].splitlines()):
        for name, city in [('alice', 'Paris'), ('bob', 'London')]:
            assert any(name in line and city in line for line in lines)


@pytest.mark.parametrize('bob_first', [True, False])
def test_dispute_does_not_suppress_independent_speaker(store, bob_first):
    tell(store, 'alice', 'My hometown is Paris.')
    if bob_first:
        tell(store, 'bob', 'My hometown is Paris.')
    tell(store, 'alice', 'My hometown is London.')
    if not bob_first:
        tell(store, 'bob', 'My hometown is Paris.')
    known = store.reason_context('hometown', 'alpha')['what_we_know']
    assert len(known) == 1 and 'bob' in known[0] and 'Paris' in known[0]


def test_dispute_beyond_ranking_window(store):
    tell(store, 'alice', 'My hometown is Paris.')
    with store.atomic(), store._connect() as db:
        db.execute("UPDATE conclusions SET created_at='2000'")
        for i in range(201):
            store.add_conclusion(f'Unrelated marker {i}.', 'alpha')
    tell(store, 'alice', 'My hometown is London.')
    ctx = store.reason_context('hometown', 'alpha')
    assert len(ctx['ranked_context']) == 2 and not ctx['what_we_know']
