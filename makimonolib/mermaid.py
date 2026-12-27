"""Mermaid 13.0.0 registration: the full engine and a Portfolio-limited ESM set, as pinned manifests.

Mermaid is a diagram renderer, so MAKIMONO does not vendor or run it here (the role boundary
excludes renderers). What is registered is the connection contract a consumer builds from:
exact npm packages, entry points, formats and license, in two scopes the user chose
(2026-12-27): `full` (every diagram type, SVG and ASCII/text output, Node >= 20 or browser,
DOM-free core) and `portfolio-esm` (the `mermaid/slim` base, which bundles no diagrams, plus
only the diagram packages Portfolio pages need, delivered as ESM). Both readers are offline
manifests; acquiring or bundling the packages is the consumer's build step, and the measured
sizes below are the installed `node_modules` bytes of the exact 13.0.0 tree, not bundle sizes.
"""
from __future__ import annotations

VERSION = '13.0.0'
LICENSE = 'MIT'
LICENSE_URL = 'https://spdx.org/licenses/MIT.html'
SOURCE_URL = 'https://github.com/mermaid-js/mermaid'
NPM_URL = 'https://www.npmjs.com/package/mermaid'

# Every diagram package the full 13.0.0 tree installs (34), each pinned at VERSION.
DIAGRAMS = (
    'agentflow', 'architecture', 'block', 'c4', 'class', 'cynefin', 'er', 'eventmodeling',
    'flowchart', 'gantt', 'gitgraph', 'info', 'ishikawa', 'journey', 'json', 'kanban',
    'mindmap', 'packet', 'pie', 'quadrant', 'radar', 'railroad', 'requirement', 'sankey',
    'sequence', 'state', 'timeline', 'treemap', 'treeview', 'usecase', 'venn', 'wardley',
    'xychart', 'zenuml',
)
# The Portfolio-limited set: the diagram types Portfolio documentation actually draws.
# Adding one is a deliberate registration change, not a consumer-side extra.
PORTFOLIO_DIAGRAMS = ('flowchart', 'sequence', 'class', 'state', 'er', 'gantt', 'pie', 'mindmap')

# Installed bytes measured on the exact 13.0.0 npm tree (2026-12-27): the full tree is
# mermaid + @mermaid-js/* (about 37 MB with transitive dependencies); the limited set is
# core + mermaid-base + shared + the eight diagram packages above.
FULL_INSTALLED_BYTES = 16729535 + 11085692
PORTFOLIO_INSTALLED_BYTES = 5022845


def _packages(diagrams):
    return [f'@mermaid-js/diagram-{name}@{VERSION}' for name in diagrams]


def full(args):
    """The full registration: all diagram types, SVG + ASCII/text, CLI and ESM entries."""
    if args:
        raise ValueError('full takes no arguments')
    return {'schema': 'mermaid-full/1', 'version': VERSION, 'license': LICENSE,
            'license_url': LICENSE_URL, 'source_url': SOURCE_URL, 'npm_url': NPM_URL,
            'package': f'mermaid@{VERSION}', 'engines': {'node': '>=20'},
            'entry_points': {'esm': 'mermaid/dist/mermaid.esm.min.mjs',
                             'slim': 'mermaid/slim', 'cli': 'mermaid'},
            'formats': ['svg', 'ascii', 'text'], 'diagrams': list(DIAGRAMS),
            'diagram_packages': _packages(DIAGRAMS),
            'installed_bytes': FULL_INSTALLED_BYTES,
            'notes': 'DOM-free core; ASCII/text output for every built-in diagram type. '
                     'Consumer acquires and bundles; MAKIMONO neither vendors nor runs it.'}


def portfolio_esm(args):
    """The Portfolio-limited registration: slim base plus eight diagram packages, ESM only."""
    if args:
        raise ValueError('portfolio-esm takes no arguments')
    return {'schema': 'mermaid-portfolio-esm/1', 'version': VERSION, 'license': LICENSE,
            'license_url': LICENSE_URL, 'source_url': SOURCE_URL, 'npm_url': NPM_URL,
            'package': f'mermaid@{VERSION}', 'entry_points': {'esm': 'mermaid/slim'},
            'formats': ['svg'], 'diagrams': list(PORTFOLIO_DIAGRAMS),
            'diagram_packages': _packages(PORTFOLIO_DIAGRAMS),
            'base_packages': [f'@mermaid-js/core@{VERSION}', f'@mermaid-js/mermaid-base@{VERSION}',
                              f'@mermaid-js/shared@{VERSION}'],
            'excluded_diagrams': [name for name in DIAGRAMS if name not in PORTFOLIO_DIAGRAMS],
            'installed_bytes': PORTFOLIO_INSTALLED_BYTES,
            'notes': 'mermaid/slim bundles no diagrams; register only the listed diagram '
                     'packages. No CLI, no ASCII/text output, no other diagram types. '
                     'Consumer (github.io Portfolio) bundles the ESM; sizes are installed '
                     'bytes, not the bundled output.'}


READERS = {'full': full, 'portfolio-esm': portfolio_esm}


def read(name, args):
    """Run reader `name` (a `READERS` key): its manifest record. No network, no arguments."""
    if not isinstance(args, dict):
        raise ValueError('arguments must be an object')
    return READERS[name](args)
