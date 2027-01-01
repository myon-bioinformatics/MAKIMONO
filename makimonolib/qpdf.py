"""qpdf 12.4.4 registration: structural PDF check/repair contract, as a pinned manifest.

qpdf is a C++ library and CLI that transforms PDF structure without rendering pages.
MAKIMONO does not vendor or run it here (no independent engine); what is registered is
the connection contract a consumer builds from: the exact upstream version, license,
entry points, and the safety conditions for feeding it untrusted PDFs. 12.4.4
(2026-12-20) fixes crafted-file crashes and resource exhaustion (use-after-free with
recovery disabled, stack overflow through chained streams, empty RC4 key crash,
linearization hint-table CPU/memory bounds, form-field hierarchy bounds), which is
why the pin is this version and not an older bundled copy. The reader is an offline
manifest; acquiring a build (native CLI/library, or a WebAssembly build for a browser
consumer) and running it on a file is the consumer's step. No official WebAssembly
build exists upstream, so a browser consumer must pin and verify its own build and
record the qpdf version inside it; an unpinned third-party wasm bundle does not
satisfy this contract.
"""
from __future__ import annotations

VERSION = '12.4.4'
RELEASED = '2026-12-20'
LICENSE = 'Apache-2.0'
LICENSE_URL = 'https://spdx.org/licenses/Apache-2.0.html'
SOURCE_URL = 'https://github.com/qpdf/qpdf'
DOCS_URL = 'https://qpdf.readthedocs.io/en/stable/'
RELEASE_NOTES_URL = 'https://qpdf.readthedocs.io/en/stable/_sources/release-notes.rst.txt'

# Capabilities a consumer may rely on; rendering and text extraction are not qpdf's.
CAPABILITIES = ('check', 'repair-xref', 'linearize', 'encrypt', 'decrypt',
                'split', 'merge', 'rotate', 'inspect-json', 'qdf')
EXCLUDED = ('render', 'text-extraction', 'ocr')

# Conditions for untrusted input, from the 12.4.4 fixes: keep the original, verify
# the engine version actually bundled, surface warnings, and compare the output.
UNTRUSTED_INPUT = (
    'preserve-original',
    'verify-bundled-version>=12.4.4',
    'surface-warnings',
    'compare-output-pages-forms-links',
    'recovered-file-may-be-incomplete',
)


def manifest(args):
    """The registration: exact pin, entry points, capabilities and safety contract."""
    if args:
        raise ValueError('manifest takes no arguments')
    return {'schema': 'qpdf-manifest/1', 'version': VERSION, 'released': RELEASED,
            'license': LICENSE, 'license_url': LICENSE_URL, 'source_url': SOURCE_URL,
            'docs_url': DOCS_URL, 'release_notes_url': RELEASE_NOTES_URL,
            'entry_points': {'cli': 'qpdf', 'library': 'libqpdf (C++20)',
                             'browser': 'consumer-pinned WebAssembly build (none official upstream)'},
            'dependencies': ['zlib', 'libjpeg'],
            'capabilities': list(CAPABILITIES), 'excluded': list(EXCLUDED),
            'untrusted_input': list(UNTRUSTED_INPUT),
            'notes': 'Structural transformation only; no rendering or text extraction. '
                     'Consumer acquires and runs a verified >=12.4.4 build and records '
                     'the bundled version; MAKIMONO neither vendors nor runs it. '
                     'Official releases are cosign/GPG signed with a sha256 file.'}


READERS = {'manifest': manifest}


def read(name, args):
    """Run reader `name` (a `READERS` key): its manifest record. No network, no arguments."""
    if not isinstance(args, dict):
        raise ValueError('arguments must be an object')
    return READERS[name](args)
