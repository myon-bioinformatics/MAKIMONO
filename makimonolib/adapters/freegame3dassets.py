"""FreeGame3DAssets: search and metadata of a CC0 3D asset library (models, PBR materials, decals, MatCaps, skyboxes).

Two readers, each one GET of the library's documented public REST API (no key, no sign-up; `llms.txt` of
https://3d.freegameui.net lists it): `search` (`GET /v1/assets?q=&kind=&category=&tag=&limit=&page=`) and `asset`
(`GET /v1/assets/<kind>/<slug>`). A reader takes the tool arguments and `get(url) -> text`; the caller owns the transport
(`source_access.fetch_bytes` behind `allow_network`), so there is no network work at import and none without it.

Only descriptions come back: names, categories, tags, sizes, the license and the page and API addresses of each asset. No
file is downloaded here. The site's terms forbid hot-linking, bulk scraping and bypassing the rate limit (600 file downloads
per 60 seconds per address), so a file is saved once through the library's own CLI and not read from this module; the
whole-catalog endpoint is deliberately not used. Every record states its license and a page URL to credit or check.
Arguments are checked before any request.
"""
from __future__ import annotations

import json, re
from typing import Any, Callable
from urllib.parse import urlencode

API = 'https://3d-api.freegameui.net/v1/assets'
SITE = 'https://3d.freegameui.net/en/'
LICENSE = 'CC0-1.0'
LICENSE_URL = 'https://creativecommons.org/publicdomain/zero/1.0/'
KINDS = {'model': 'models', 'material': 'materials', 'decal': 'decals', 'matcap': 'matcaps', 'skybox': 'skyboxes'}   # kind → site path
MAX_RESULTS = 50
_SLUG = re.compile(r'[a-z0-9][a-z0-9-]{0,127}')
_TAG = re.compile(r'[a-z0-9_]{1,32}:[a-z0-9_-]{1,64}')
_ARGUMENTS = {'search': {'query', 'kind', 'category', 'tag', 'limit', 'page'}, 'asset': {'kind', 'slug'}}


def _word(value: Any, pattern: re.Pattern, what: str) -> str:
    text = value.strip().lower() if isinstance(value, str) else ''
    if not pattern.fullmatch(text):
        raise ValueError(f'invalid {what}')
    return text


def _count(value: Any, what: str, low: int, high: int | None = None) -> int:
    if type(value) is not int or value < low or (high is not None and value > high):
        raise ValueError(f'{what} is an integer from {low}' + (f' to {high}' if high else ''))
    return value


def _kind(value: Any) -> str:
    kind = value.strip().lower() if isinstance(value, str) else ''
    if kind not in KINDS:
        raise ValueError('kind is one of ' + ', '.join(KINDS))
    return kind


def _text(value: Any, field: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f'unexpected answer: {field} is not text')
    return value


def _summary(item: Any) -> dict:
    """One asset of an answer as a record: identity, names, category, tags, license and the page to credit."""
    if not isinstance(item, dict) or item.get('kind') not in KINDS or not _SLUG.fullmatch(str(item.get('slug', ''))):
        raise ValueError('unexpected answer: an asset without a known kind and slug')
    if item.get('license') != LICENSE:
        raise ValueError('unexpected answer: an asset that is not CC0')
    kind, slug = item['kind'], item['slug']
    tags = item.get('tags', [])
    if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
        raise ValueError('unexpected answer: tags are not text')
    return {'id': f'{kind}/{slug}', 'kind': kind, 'slug': slug, 'name': _text(item.get('name'), 'name'),
            'name_ja': item.get('name_ja'), 'category': item.get('category_id'), 'subcategory': item.get('subcategory_id'),
            'category_ja': item.get('category'), 'subcategory_ja': item.get('subcategory'), 'tags': tags,
            'license': LICENSE, 'license_url': LICENSE_URL, 'source_url': f'{SITE}{KINDS[kind]}/{slug}',
            'api_url': f'{API}/{kind}/{slug}', 'updated_at': item.get('updated_at')}


def search(args: dict, get: Callable[[str], str]) -> dict:
    """Assets matching a noun, kind, category id or `namespace:value` tag (one page): summaries, with the total."""
    query = args.get('query', '')
    if not isinstance(query, str) or len(query) > 100:
        raise ValueError('query is text of at most 100 characters')
    params = {'q': query.strip() or None,
              'kind': _kind(args['kind']) if args.get('kind') is not None else None,
              'category': _word(args['category'], _SLUG, 'category') if args.get('category') is not None else None,
              'tag': _word(args['tag'], _TAG, 'tag') if args.get('tag') is not None else None,
              'limit': _count(args.get('limit', 10), 'limit', 1, MAX_RESULTS), 'page': _count(args.get('page', 1), 'page', 1)}
    url = API + '?' + urlencode({key: value for key, value in params.items() if value is not None})
    data = json.loads(get(url))
    if not isinstance(data, dict) or not isinstance(data.get('items'), list) or any(
            type(data.get(key)) is not int for key in ('total', 'page', 'limit')):
        raise ValueError('unexpected answer: not an asset list')
    return {'schema': 'freegame3dassets-search/1', 'query': query.strip(), 'kind': params['kind'], 'total': data['total'],
            'page': data['page'], 'limit': data['limit'], 'license': LICENSE, 'license_url': LICENSE_URL, 'api_url': url,
            'items': [_summary(item) for item in data['items']]}


def asset(args: dict, get: Callable[[str], str]) -> dict:
    """One asset: its summary, descriptions, the library's own measurements and its files (name, size, sha256, never the bytes)."""
    kind, slug = _kind(args.get('kind')), _word(args.get('slug'), _SLUG, 'slug')
    data = json.loads(get(f'{API}/{kind}/{slug}'))
    record = _summary(data)
    if (record['kind'], record['slug']) != (kind, slug):
        raise ValueError('unexpected answer: another asset than the one asked for')
    files, meta = data.get('files', []), data.get('meta', {})
    if not isinstance(files, list) or not all(isinstance(entry, dict) for entry in files) or not isinstance(meta, dict):
        raise ValueError('unexpected answer: files or meta are not data')
    return {'schema': 'freegame3dassets-asset/1', **record, 'description': data.get('description'),
            'description_en': data.get('description_en'),
            'meta': {key: value for key, value in meta.items() if key != 'search_tags'},
            'files': [{'role': entry.get('role'), 'filename': entry.get('filename'), 'content_type': entry.get('content_type'),
                       'size': entry.get('size'), 'sha256': entry.get('sha256'), 'downloadable': entry.get('downloadable') is True,
                       'download_url': entry.get('download_url') if entry.get('downloadable') is True else None}
                      for entry in files]}


READERS = {'search': search, 'asset': asset}


def read(name: str, args: dict, get: Callable[[str], str]) -> dict:
    """Run reader `name` (a `READERS` key) with `get`: its record. Argument names outside the reader's own are errors."""
    if not isinstance(args, dict) or set(args) - _ARGUMENTS[name]:
        raise ValueError('unknown argument name for ' + name)
    return READERS[name](args, get)
