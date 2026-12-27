"""Wolfram|Alpha registration: offline; the transport is injected and sockets are blocked."""
import io
import json
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import pytest

from makimonolib import source_access as source
from makimonolib import wolfram

pytestmark = pytest.mark.usefixtures('forbid_network')
KEY = 'TESTAB-0123456789'


def test_handoff_gives_the_text_to_copy_and_an_address_without_it():
    record = source.default_registry().invoke('wolfram', 'handoff', {'query': ' 1 u\n to kg '})['data']
    assert (record['schema'], record['copy'], record['open_url'], record['needs_key']) == (
        'wolfram-handoff/1', '1 u to kg', 'https://www.wolframalpha.com/', False)
    parts = urlsplit(record['open_url'])
    assert not parts.query and not parts.fragment and parts.path == '/'      # no deep link made from a visitor's input


def test_link_is_for_a_query_the_author_wrote():
    url = source.default_registry().invoke('wolfram', 'link', {'query': 'electron mass in kg & u'})['data']['url']
    parts = urlsplit(url)
    assert (parts.scheme, parts.hostname, parts.path) == ('https', 'www.wolframalpha.com', '/input')
    assert parse_qs(parts.query) == {'i': ['electron mass in kg & u']}


def test_answer_makes_one_get_and_credits_the_service_without_the_key():
    asked = []
    record = wolfram.read('answer', {'query': 'electron mass'}, lambda url: asked.append(url) or ' about 9.109×10^-31 kg \n', KEY)
    parts = urlsplit(asked[0])
    assert len(asked) == 1 and parts.scheme == 'https' and parts.hostname == 'api.wolframalpha.com' and parts.path == '/v1/result'
    assert parse_qs(parts.query) == {'appid': [KEY], 'i': ['electron mass'], 'units': ['metric']}
    assert record['answer'] == 'about 9.109×10^-31 kg' and record['credit'] == 'Computed by Wolfram|Alpha'
    assert KEY not in json.dumps(record)


@pytest.mark.parametrize('code, kind', [(501, LookupError), (403, RuntimeError), (400, RuntimeError)])
def test_errors_never_show_the_key(code, kind):
    def get(url):
        raise HTTPError(url, code, f'refused {url}', {}, io.BytesIO())
    with pytest.raises(kind) as caught:
        wolfram.read('answer', {'query': 'x'}, get, KEY)
    assert KEY not in str(caught.value) and caught.value.__suppress_context__


@pytest.mark.parametrize('name, args', [
    ('handoff', {}), ('handoff', {'query': ''}), ('handoff', {'query': 5}), ('link', {'query': 'x' * 201}), ('link', {'query': 'a\x00b'}),
    ('handoff', {'query': 'x', 'appid': KEY}), ('answer', {'query': 'x', 'units': 'nautical'}), ('answer', {'query': 'x', 'appid': KEY}),
])
def test_bad_arguments_are_refused_before_any_request(name, args):
    asked = []
    with pytest.raises(ValueError):
        wolfram.read(name, args, *((asked.append, KEY) if name == 'answer' else ()))
    assert asked == []


def test_answer_needs_allow_network_and_the_callers_own_key(monkeypatch):
    registry = source.default_registry()
    with pytest.raises(ValueError, match='allow_network'):
        registry.invoke('wolfram', 'answer', {'query': 'x'})
    monkeypatch.delenv('WOLFRAM_APP_ID', raising=False)
    with pytest.raises(ValueError, match='WOLFRAM_APP_ID'):
        registry.invoke('wolfram', 'answer', {'query': 'x'}, allow_network=True)
