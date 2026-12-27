"""Omakase Icons provider: offline fixtures only; the transport is injected and sockets are blocked."""

from pathlib import Path

import pytest

from makimonolib import omakase_icons as icons
from makimonolib import source_access as source

FIXTURES = Path(__file__).resolve().parents[1] / 'fixtures' / 'omakase_icons'
INDEX = (FIXTURES / 'llms.txt').read_text(encoding='utf-8')
HOME_SVG = (FIXTURES / 'home.svg').read_text(encoding='utf-8').strip()


pytestmark = pytest.mark.usefixtures('forbid_network')


def answering(payload, asked):
    def get(url):
        asked.append(url)
        return payload
    return get


def test_search_reads_the_index_once_and_states_license_and_source():
    asked = []
    record = icons.read('search', {'query': ' chevron '}, answering(INDEX, asked))
    assert asked == ['https://icons.oma-kase.com/llms.txt']
    assert (record['schema'], record['query'], record['total'], record['limit']) == (
        'omakase-icons-search/1', 'chevron', 2, 10)
    assert (record['license'], record['license_url']) == ('MIT', 'https://spdx.org/licenses/MIT.html')
    first = record['items'][0]
    assert (first['name'], first['component']) == ('chevron-left', 'ChevronLeftIcon')
    assert first['source_url'] == 'https://icons.oma-kase.com/icons/chevron-left'
    assert first['svg_url'] == 'https://icons.oma-kase.com/svg/stroke/rounded/chevron-left.svg'
    assert first['license'] == 'MIT'


def test_search_matches_component_names_and_limits_the_page():
    record = icons.read('search', {'query': 'Icon', 'limit': 2}, answering(INDEX, []))
    assert record['total'] == 5
    assert [item['name'] for item in record['items']] == ['home', 'search']


def test_search_without_a_query_lists_from_the_top():
    record = icons.read('search', {}, answering(INDEX, []))
    assert (record['query'], record['total'], len(record['items'])) == ('', 5, 5)


def test_search_rejects_an_index_without_icons():
    with pytest.raises(ValueError):
        icons.read('search', {}, answering('# Omakase Icons\n', []))


@pytest.mark.parametrize('args', [
    {'query': 5}, {'query': 'x' * 101}, {'limit': 0}, {'limit': 51}, {'limit': True}, {'limit': '3'},
    {'variant': 'solid'},
])
def test_search_rejects_bad_arguments_before_any_request(args):
    asked = []
    with pytest.raises(ValueError):
        icons.read('search', args, answering(INDEX, asked))
    assert asked == []


def test_icon_fetches_one_svg_and_states_license_and_source():
    asked = []
    record = icons.read('icon', {'name': 'Home'}, answering(HOME_SVG, asked))
    assert asked == ['https://icons.oma-kase.com/svg/stroke/rounded/home.svg']
    assert (record['schema'], record['name'], record['variant'], record['corner']) == (
        'omakase-icons-icon/1', 'home', 'stroke', 'rounded')
    assert (record['license'], record['source_url']) == ('MIT', 'https://icons.oma-kase.com/icons/home')
    assert record['svg'] == HOME_SVG
    assert record['bytes'] == len(HOME_SVG.encode('utf-8'))


def test_icon_builds_the_variant_and_corner_into_the_address():
    asked = []
    icons.read('icon', {'name': 'chevron-left', 'variant': 'Duotone', 'corner': 'sharp'},
               answering(HOME_SVG, asked))
    assert asked == ['https://icons.oma-kase.com/svg/duotone/sharp/chevron-left.svg']


def test_icon_rejects_a_non_svg_answer():
    with pytest.raises(ValueError):
        icons.read('icon', {'name': 'home'}, answering('<html>not found</html>', []))


@pytest.mark.parametrize('args', [
    {}, {'name': ''}, {'name': 'Home Icon'}, {'name': '../home'}, {'name': 3},
    {'name': 'home', 'variant': 'outline'}, {'name': 'home', 'corner': 'round'},
    {'name': 'home', 'size': 20},
])
def test_icon_rejects_bad_arguments_before_any_request(args):
    asked = []
    with pytest.raises(ValueError):
        icons.read('icon', args, answering(HOME_SVG, asked))
    assert asked == []


def test_registry_requires_allow_network_for_both_readers():
    registry = source.default_registry()
    for operation, arguments in (('search', {}), ('icon', {'name': 'home'})):
        with pytest.raises(ValueError, match='allow_network'):
            registry.invoke('omakase-icons', operation, arguments)
