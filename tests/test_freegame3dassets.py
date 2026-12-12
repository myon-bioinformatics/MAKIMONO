"""FreeGame3DAssets provider: offline fixtures only; the transport is injected and sockets are blocked."""

import copy
import json
import socket
from pathlib import Path

import pytest

from makimonolib import source_access as source
from makimonolib.adapters import freegame3dassets as fg

FIXTURES = Path(__file__).resolve().parents[1] / 'fixtures' / 'freegame3dassets'
SEARCH = json.loads((FIXTURES / 'search_axe.json').read_text(encoding='utf-8'))
ASSET = json.loads((FIXTURES / 'asset_axe.json').read_text(encoding='utf-8'))
ID = 'model/anime-axe-kit'


@pytest.fixture(autouse=True)
def forbid_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError('unexpected network access')
    monkeypatch.setattr(socket.socket, 'connect', blocked)
    monkeypatch.setattr(socket, 'create_connection', blocked)


def answering(payload, asked):
    def get(url):
        asked.append(url)
        return json.dumps(payload)
    return get


def test_search_builds_one_request_and_states_license_and_source():
    asked = []
    record = fg.read('search', {'query': ' axe ', 'kind': 'Model', 'category': 'props', 'tag': 'object:axe', 'limit': 2, 'page': 1},
                     answering(SEARCH, asked))
    assert asked == ['https://3d-api.freegameui.net/v1/assets?q=axe&kind=model&category=props&tag=object%3Aaxe&limit=2&page=1']
    assert (record['schema'], record['query'], record['kind'], record['api_url']) == ('freegame3dassets-search/1', 'axe', 'model', asked[0])
    assert (record['total'], record['page'], record['limit'], len(record['items'])) == (SEARCH['total'], 1, SEARCH['limit'], 2)
    assert (record['license'], record['license_url']) == ('CC0-1.0', 'https://creativecommons.org/publicdomain/zero/1.0/')
    first = record['items'][0]
    assert first['id'] == ID and first['license'] == 'CC0-1.0'
    assert first['source_url'] == 'https://3d.freegameui.net/en/models/anime-axe-kit'
    assert first['api_url'] == 'https://3d-api.freegameui.net/v1/assets/model/anime-axe-kit'
    assert (first['category'], first['subcategory'], first['name_ja']) == ('props', 'weapons', '装飾斧キット')
    assert first['tags'] == SEARCH['items'][0]['tags']
    assert not {'files', 'search_text', 'thumb_url'} & set(first)


def test_search_defaults_ask_for_one_small_page_without_filters():
    asked = []
    record = fg.read('search', {}, answering({'items': [], 'total': 0, 'page': 1, 'limit': 10}, asked))
    assert asked == ['https://3d-api.freegameui.net/v1/assets?limit=10&page=1']
    assert (record['items'], record['total'], record['kind'], record['query']) == ([], 0, None, '')


@pytest.mark.parametrize('args', [
    {'query': 5}, {'query': 'x' * 101}, {'kind': 'font'}, {'kind': 3}, {'category': 'Bad Category'}, {'category': 3},
    {'tag': 'axe'}, {'tag': 'a:b:c'}, {'limit': 0}, {'limit': 51}, {'limit': True}, {'limit': '3'}, {'page': 0}, {'page': 1.5},
    {'color': 'red'},
])
def test_search_rejects_bad_arguments_before_any_request(args):
    asked = []
    with pytest.raises(ValueError):
        fg.read('search', args, answering(SEARCH, asked))
    assert asked == []


def test_search_rejects_an_answer_that_is_not_a_list_of_cc0_assets():
    def run(payload):
        return fg.read('search', {}, answering(payload, []))
    for payload in ([], {'items': {}, 'total': 0, 'page': 1, 'limit': 10}, {'items': [], 'total': '0', 'page': 1, 'limit': 10},
                    {'items': [], 'total': True, 'page': 1, 'limit': 10}, {'items': [], 'total': 0, 'page': 1}):
        with pytest.raises(ValueError, match='not an asset list'):
            run(payload)
    page = {'total': 1, 'page': 1, 'limit': 10}
    item = SEARCH['items'][0]
    for bad, message in (
            ('x', 'known kind and slug'), ({**item, 'kind': 'font'}, 'known kind and slug'), ({**item, 'slug': 'Bad Slug'}, 'known kind and slug'),
            ({**item, 'license': 'CC-BY-4.0'}, 'not CC0'), ({k: v for k, v in item.items() if k != 'license'}, 'not CC0'),
            ({**item, 'tags': 'axe'}, 'tags are not text'), ({**item, 'tags': [1]}, 'tags are not text'),
            ({**item, 'name': None}, 'name is not text')):
        with pytest.raises(ValueError, match=message):
            run({**page, 'items': [bad]})
    with pytest.raises(ValueError):
        fg.read('search', {}, lambda url: 'not json')


def test_asset_returns_metadata_and_file_facts_but_no_download_for_a_preview_file():
    asked = []
    record = fg.read('asset', {'kind': 'model', 'slug': 'anime-axe-kit'}, answering(ASSET, asked))
    assert asked == ['https://3d-api.freegameui.net/v1/assets/model/anime-axe-kit']
    assert (record['schema'], record['id'], record['license']) == ('freegame3dassets-asset/1', ID, 'CC0-1.0')
    assert record['source_url'] == 'https://3d.freegameui.net/en/models/anime-axe-kit'
    assert record['description'] == ASSET['description'] and record['description_en'] == ASSET['description_en']
    assert record['meta'] == {k: v for k, v in ASSET['meta'].items() if k != 'search_tags'} and 'stats' in record['meta']
    by_role = {entry['role']: entry for entry in record['files']}
    assert set(by_role) == {'glb', 'fbx_zip', 'thumb'}
    glb = by_role['glb']
    assert (glb['filename'], glb['size'], glb['sha256'], glb['downloadable']) == (
        'anime-axe-kit.glb', 4817604, '1a6937bdd38a54bbc3b45f09e67d9cd0673d6e7b5ff9e5395ad95be416de5974', True)
    assert glb['download_url'] == 'https://3d-api.freegameui.net/files/models/anime-axe-kit/1a6937bdd38a/glb.glb?dl=1'
    assert by_role['thumb']['downloadable'] is False and by_role['thumb']['download_url'] is None


def test_asset_rejects_bad_arguments_and_unexpected_answers():
    asked = []
    for args in ({}, {'kind': 'model'}, {'slug': 'anime-axe-kit'}, {'kind': 'font', 'slug': 'x'}, {'kind': 'model', 'slug': '../x'},
                 {'kind': 'model', 'slug': 5}, {'kind': 'model', 'slug': 'x', 'extra': 1}):
        with pytest.raises(ValueError):
            fg.read('asset', args, answering(ASSET, asked))
    assert asked == []
    ask = {'kind': 'model', 'slug': 'anime-axe-kit'}
    with pytest.raises(ValueError, match='another asset'):
        fg.read('asset', {'kind': 'model', 'slug': 'anime-beast-axe-kit'}, answering(ASSET, asked))
    with pytest.raises(ValueError, match='another asset'):
        fg.read('asset', {'kind': 'decal', 'slug': 'anime-axe-kit'}, answering(ASSET, asked))
    for field, value in (('files', {}), ('files', [1]), ('meta', [])):
        with pytest.raises(ValueError, match='not data'):
            fg.read('asset', ask, answering({**copy.deepcopy(ASSET), field: value}, asked))
    bare = {k: v for k, v in ASSET.items() if k not in ('files', 'meta')}
    assert fg.read('asset', ask, answering(bare, asked))['files'] == []


def test_registry_needs_opt_in_and_makes_one_bounded_get(monkeypatch):
    registry = source.default_registry()
    arguments = {'query': 'axe', 'limit': 2}
    with pytest.raises(ValueError, match='allow_network'):
        registry.invoke('freegame3dassets', 'search', arguments)
    seen = []

    def fetch(url, **options):
        seen.append((url, options))
        return json.dumps(SEARCH).encode('utf-8'), 'utf-8'
    monkeypatch.setattr(source, 'fetch_bytes', fetch)
    result = registry.invoke('freegame3dassets', 'search', arguments, allow_network=True)
    assert (result['provider'], result['operation'], result['data']['items'][0]['id']) == ('freegame3dassets', 'search', ID)
    assert seen == [('https://3d-api.freegameui.net/v1/assets?q=axe&limit=2&page=1',
                     {'accept': 'application/json', 'content_types': {'application/json'}, 'label': 'JSON'})]
    with pytest.raises(ValueError, match='unknown argument'):
        registry.invoke('freegame3dassets', 'search', {'name': 'asset'}, allow_network=True)
    assert len(seen) == 1
    with pytest.raises(ValueError, match='unknown source operation'):
        registry.invoke('freegame3dassets', 'download', {}, allow_network=True)
