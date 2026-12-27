"""Omakase Icons: search and fetch of an MIT icon set (297 icons, 4 styles, 2 corner shapes).

Two readers, each one GET of what the site documents for programs in https://icons.oma-kase.com/llms.txt
(no key, no sign-up, CORS open): `search` reads that index once and matches icon and component names
locally, and `icon` reads one plain SVG (`GET /svg/<variant>/<corner>/<name>.svg`). A reader takes the
tool arguments and `get(url) -> text`; the caller owns the transport (`source_access.fetch_bytes`
behind `allow_network`), so there is no network work at import and none without it.

The flat icons are MIT (version 1.0.0, 2026-12-24; within version 1, icon and component names do not
change or disappear without a major version), so `icon` returns the SVG text itself, with its license
and page address stated in the record. The 3D pictures are not read here: the free 512px coin may be
used commercially but not resold as an icon pack, and the 2048px pictures need the paid 3D licence.
The site also runs an MCP server (https://icons.oma-kase.com/mcp: search_icons, get_icon,
get_3d_icon, list_icons); this provider is the plain-GET route to the same set, not a wrapper of it.
Arguments are checked before any request.
"""
from __future__ import annotations

import re
from typing import Any, Callable

SITE = 'https://icons.oma-kase.com'
INDEX = f'{SITE}/llms.txt'
LICENSE = 'MIT'
LICENSE_URL = 'https://spdx.org/licenses/MIT.html'
VARIANTS = ('stroke', 'solid', 'duotone', 'twotone')
CORNERS = ('rounded', 'sharp')
MAX_RESULTS = 50
_NAME = re.compile(r'[a-z0-9][a-z0-9-]{0,63}')
_ENTRY = re.compile(r'^- ([a-z0-9][a-z0-9-]*) → ([A-Za-z][A-Za-z0-9]*Icon): (https://icons\.oma-kase\.com/icons/[a-z0-9-]+)$', re.M)
_ARGUMENTS = {'search': {'query', 'limit'}, 'icon': {'name', 'variant', 'corner'}}


def _choice(value: Any, choices: tuple[str, ...], what: str) -> str:
    text = value.strip().lower() if isinstance(value, str) else ''
    if text not in choices:
        raise ValueError(f'{what} is one of ' + ', '.join(choices))
    return text


def _summary(name: str, component: str, source_url: str) -> dict:
    """One icon of the index as a record: identity, component name, license and the pages to credit or fetch."""
    return {'name': name, 'component': component, 'license': LICENSE, 'license_url': LICENSE_URL,
            'source_url': source_url, 'svg_url': f'{SITE}/svg/stroke/rounded/{name}.svg'}


def search(args: dict, get: Callable[[str], str]) -> dict:
    """Icons whose name or component name contains the query (one page): summaries, with the match total."""
    query = args.get('query', '')
    if not isinstance(query, str) or len(query) > 100:
        raise ValueError('query is text of at most 100 characters')
    limit = args.get('limit', 10)
    if type(limit) is not int or not 1 <= limit <= MAX_RESULTS:
        raise ValueError(f'limit is an integer from 1 to {MAX_RESULTS}')
    entries = _ENTRY.findall(get(INDEX))
    if not entries:
        raise ValueError('unexpected answer: the index lists no icons')
    needle = query.strip().lower()
    matched = [entry for entry in entries if needle in entry[0] or needle in entry[1].lower()]
    return {'schema': 'omakase-icons-search/1', 'query': query.strip(), 'total': len(matched),
            'limit': limit, 'license': LICENSE, 'license_url': LICENSE_URL, 'index_url': INDEX,
            'items': [_summary(*entry) for entry in matched[:limit]]}


def icon(args: dict, get: Callable[[str], str]) -> dict:
    """One icon as SVG text: the drawing itself, its variant and corner, license and source page."""
    name = args.get('name')
    if not isinstance(name, str) or not _NAME.fullmatch(name.strip().lower()):
        raise ValueError('name is an icon name such as home or chevron-left')
    name = name.strip().lower()
    variant = _choice(args.get('variant', 'stroke'), VARIANTS, 'variant')
    corner = _choice(args.get('corner', 'rounded'), CORNERS, 'corner')
    url = f'{SITE}/svg/{variant}/{corner}/{name}.svg'
    svg = get(url).strip()
    if not (svg.startswith('<svg') and svg.endswith('</svg>')):
        raise ValueError('unexpected answer: not an SVG document')
    return {'schema': 'omakase-icons-icon/1', 'name': name, 'variant': variant, 'corner': corner,
            'license': LICENSE, 'license_url': LICENSE_URL, 'source_url': f'{SITE}/icons/{name}',
            'svg_url': url, 'bytes': len(svg.encode('utf-8')), 'svg': svg}


READERS = {'search': search, 'icon': icon}


def read(name: str, args: dict, get: Callable[[str], str]) -> dict:
    """Run reader `name` (a `READERS` key) with `get`: its record. Argument names outside the reader's own are errors."""
    if not isinstance(args, dict) or set(args) - _ARGUMENTS[name]:
        raise ValueError('unknown argument name for ' + name)
    return READERS[name](args, get)
