# Source access: one retrieval, repeated local extraction

Issue #107. The goal is useful access to public information even without a
provider API. This first slice puts existing Wikipedia API calls and saved HTML
extraction behind `Registry.invoke(provider, operation, arguments)`. It is a
Python/stdlib layer, independent of MCP, Node, Playwright and browser launch.
Existing MCP catalog/tool names remain unchanged; no generic network tool is
registered on the server. Thin MCP/UI wrappers can call selected operations later.
Niconico ownership transfer stays in PR #108; this slice does not depend on it.

## Operations

| Provider / operation | Input | Behavior |
| --- | --- | --- |
| `html / extract` | `snapshot`, optional `profile` | Offline extraction, hash checked, no requests |
| `media / read` | `url`, optional `items`, `snapshot`, `wave`, `pack` | Compose bounded reading evidence; BlueProbe/SSIS/TalkCompress are loaded only for the requested option |
| `wikipedia / article` | `title`, optional `lang` | Delegates to existing API implementation and TTL/LRU cache |
| `pokeapi / pokemon` | `name` (or id) | One GET of PokéAPI `pokemon/<name>`; bounded LRU cache; needs `allow_network=True` |
| `pokeapi / source` | `source` (JSON text or object), optional `url` | The same reader on JSON you already have (browser view-source / raw tab); no network |
| `freegame3dassets / search` | optional `query`, `kind`, `category`, `tag`, `limit` (1 to 50, default 10), `page` | One GET of the library's asset list; summaries with license and page URL; needs `allow_network=True` |
| `freegame3dassets / asset` | `kind`, `slug` | One GET of one asset's details: descriptions, measurements, file names, sizes and SHA-256; no file is downloaded; needs `allow_network=True` |
| `omakase-icons / search` | optional `query`, `limit` (1 to 50, default 10) | One GET of the icon index (`llms.txt`); name/component matches with license and page URL; needs `allow_network=True` |
| `omakase-icons / icon` | `name`, optional `variant`, `corner` | One GET of one plain SVG; the SVG text with license and source page; needs `allow_network=True` |
| `mermaid / full` | none | Offline pinned manifest of Mermaid 13.0.0 (all 34 diagram types, SVG + ASCII/text); nothing is downloaded or run |
| `mermaid / portfolio-esm` | none | Offline pinned manifest of the Portfolio-limited ESM set (`mermaid/slim` + 8 diagram packages); nothing is downloaded or run |
| `qpdf / manifest` | none | Offline pinned manifest of qpdf 12.4.4 (structural PDF check/repair, Apache-2.0); nothing is downloaded or run |
| `wolfram / handoff` | `query` | Offline: the text to copy and the Wolfram\|Alpha address to open, for a public page; no key, no request |
| `wolfram / link` | `query` | Offline: a deep link to one result, for a query the page's author wrote |
| `wolfram / answer` | `query`, optional `units` (`metric`, `imperial`) | One GET of the Short Answers API with the caller's own AppID (`WOLFRAM_APP_ID`); needs `allow_network=True` |

Registration is trusted Python code. Unknown provider/operation, duplicate
registration and invalid argument names are errors. Request JSON contains data,
not Python or JS code. The registry returns `{provider, operation, data}` and
preserves provider-specific result fields; it does not invent completeness for
Wikipedia or silently flatten its headings. Existing Wikipedia MCP calls are
unmodified. The new registry requires `allow_network=True` for API operations,
even if the underlying cache happens to be warm. There is no paid inference.

## PokéAPI: the API, or the page source you already have

`pokeapi / pokemon` and `pokeapi / source` return one record (`pokeapi-pokemon/1`: id, name, height and weight in
m / kg, types, abilities with `hidden`, base stats, a `markdown` summary built by the vendored `markdown.py` table
helper, and `source` = url / SHA-256 / bytes). The API path makes one bounded GET (the same `fetch_bytes` as HTML
snapshots: 15 s, 2 MiB, no redirect, no compression), validates the name before any request, and keeps a small
LRU because PokéAPI's fair-use policy asks clients to cache. Only the fields the record needs are read; the rest of
a real response (moves, sprites, game indices) is ignored.

The second way in needs no API client and no network from this process: open
`https://pokeapi.co/api/v2/pokemon/ditto` in a browser (its raw JSON, or "view source"), copy the text, and hand it over:

```sh
python -m makimonolib.source_access request.json
# {"provider": "pokeapi", "operation": "source", "arguments": {"source": {…pasted JSON object…}}}
```

`source` may be the text itself or the pasted object (no string escaping needed). Both paths share one parser, so the
record is identical (`fixtures/pokeapi/ditto.json` is a trimmed, reviewed copy used by the tests). Same shape as the
Wikipedia tool: structured provider data when an API exists, saved page source when only the browser has it. The Pages
`#wiki` form could call PokéAPI directly the same way (it allows cross-origin reads); that is a later, separate slice.

## FreeGame3DAssets: CC0 3D assets, search and metadata only

`freegame3dassets / search` and `freegame3dassets / asset` read the library at https://3d.freegameui.net (3D models,
PBR materials, decals, MatCaps and skyboxes). They use only what the library documents for programs: its public REST API,
listed in https://3d.freegameui.net/llms.txt (no key, no sign-up, CORS open), and its terms at
https://3d.freegameui.net/terms. `search` makes one `GET https://3d-api.freegameui.net/v1/assets?q=&kind=&category=&tag=&limit=&page=`
(`kind` is model, material, decal, matcap or skybox; `category` is a category id such as `props`; `tag` is `namespace:value`
such as `object:axe`). `asset` makes one `GET /v1/assets/<kind>/<slug>`. Both go through the same bounded
`fetch_bytes` as PokéAPI (15 s, 2 MiB, no redirect), after the arguments are checked, and only with `allow_network=True`.

```python
from makimonolib.source_access import default_registry

found = default_registry().invoke('freegame3dassets', 'search', {'query': 'axe', 'kind': 'model', 'limit': 5}, allow_network=True)
detail = default_registry().invoke('freegame3dassets', 'asset', {'kind': 'model', 'slug': 'anime-axe-kit'}, allow_network=True)
```

Every record carries `license` (`CC0-1.0`), `license_url` and a `source_url` (the asset's page); an asset the API does not
call CC0 is an error, not a record. `search` gives `freegame3dassets-search/1` (query, kind, total, page, limit, the request's
`api_url` and the asset summaries: id, names, category and subcategory ids, tags, update time; no image or file address). `asset` gives
`freegame3dassets-asset/1`: the summary plus both descriptions, the library's own measurements (`meta`: triangle counts,
`size_m`, resolution and so on, without its search keywords) and `files`: role, file name, content type, size, SHA-256 and
`downloadable`; `download_url` is set only for a downloadable file, exactly as the API gives it. Nothing is downloaded here.

What the terms ask of a caller, which this provider keeps by construction: the whole-catalog endpoint, scraping and bulk
download are not used; `limit` is at most 50; one request per call; no page HTML is read; thumbnail and preview addresses
are not returned, so nothing invites hot-linking (the terms forbid loading the site's files from another site or app).
Save a file once with the library's own CLI (its `download` command, which verifies the SHA-256; see llms.txt) and keep it
in the project that uses it. File downloads are limited to 600 requests per 60 seconds per address. The assets are CC0 and
need no credit; the terms also ask that a game using them (every asset is made with generative AI) discloses that to a
platform that requires it. The site's robots.txt allows all agents; the API host's robots.txt holds only the Content Signals
preamble, with no rule and no signal set. These terms were read on 2026-12-13 (last revised 2026-12-12 by the operator) and
can change without notice.

Tests (`tests/test_freegame3dassets.py`) use only `fixtures/freegame3dassets/*.json`, two small reviewed copies of real API
answers with the search keywords cut, behind an injected transport and blocked sockets. No asset file (GLB, FBX, PNG) is
stored in this repository.

## Omakase Icons: MIT icons, index search and one SVG

`omakase-icons / search` and `omakase-icons / icon` read the icon set at https://icons.oma-kase.com
(297 icons in stroke, solid, duotone and twotone, rounded or sharp). They use only what the site
documents for programs in https://icons.oma-kase.com/llms.txt (no key, no sign-up, CORS open):
`search` makes one `GET /llms.txt` and matches icon and component names locally (`query` is a
substring of either, `limit` is at most 50), and `icon` makes one
`GET /svg/<variant>/<corner>/<name>.svg`. Both go through the same bounded `fetch_bytes` as PokéAPI
(15 s, 2 MiB, no redirect), after the arguments are checked, and only with `allow_network=True`.

```python
from makimonolib.source_access import default_registry

found = default_registry().invoke('omakase-icons', 'search', {'query': 'chevron'}, allow_network=True)
home = default_registry().invoke('omakase-icons', 'icon', {'name': 'home', 'variant': 'duotone'}, allow_network=True)
```

Every record carries `license` (`MIT`), `license_url` and a `source_url` (the icon's page). The flat
icons are MIT, so unlike FreeGame3DAssets above, `icon` returns the drawing itself:
`omakase-icons-icon/1` is the name, variant, corner, the SVG text and its byte count. `search` gives
`omakase-icons-search/1`: the query, the match total, and summaries (name, component name such as
`ChevronLeftIcon`, page and default SVG addresses). Version 1.0.0 (2026-12-24) is the stable
release: within version 1, icon and component names do not change or disappear without a major
version, which is what makes name-based lookup here safe to keep.

What is deliberately not read: the 3D pictures. The free 512px coin may be used commercially but
not resold as an icon pack, and the 2048px pictures need the paid 3D licence, so neither is fetched
here. The site also runs an MCP server (https://icons.oma-kase.com/mcp: `search_icons`, `get_icon`,
`get_3d_icon`, `list_icons`, no sign-in) and ships npm packages (`@uv-foundry/icons-core` and
framework variants) plus Figma and Framer plugins; this provider is the plain-GET route to the same
set for callers that already speak the source registry, not a wrapper of the MCP server. These terms
were read on 2026-12-27 and can change without notice.

Tests (`tests/test_omakase_icons.py`) use only `fixtures/omakase_icons/` (a trimmed copy of the index
and one real SVG), behind an injected transport and blocked sockets.

## Mermaid: full engine and Portfolio-limited ESM, registered as manifests

Mermaid is a diagram renderer, so it is not vendored or run here; the registry holds the
connection contract a consumer builds from, in the two scopes chosen on 2026-12-27.
`mermaid / full` pins `mermaid@13.0.0` (MIT, Node >= 20, DOM-free core) with all 34 diagram
packages, the ESM and CLI entry points, and SVG plus ASCII/text output for every built-in
diagram type. `mermaid / portfolio-esm` pins the same version through `mermaid/slim` — the
base that bundles no diagrams — plus only the eight diagram packages Portfolio pages draw
(flowchart, sequence, class, state, er, gantt, pie, mindmap), ESM and SVG only: no CLI, no
ASCII/text output, and the other 26 diagram types are listed as excluded. Adding a diagram
type to the limited set is a deliberate registration change here, not a consumer-side extra.

```python
from makimonolib.source_access import default_registry

full = default_registry().invoke('mermaid', 'full', {})
limited = default_registry().invoke('mermaid', 'portfolio-esm', {})
```

Both records (`mermaid-full/1`, `mermaid-portfolio-esm/1`) carry the exact package pins,
license and source URLs, and `installed_bytes` measured on the exact 13.0.0 npm tree
(2026-12-27): about 27.8 MB for `mermaid` + `@mermaid-js/*` (about 37 MB with transitive
dependencies) against about 5.0 MB for the limited set. Those are installed bytes, not
bundled output sizes; acquiring and bundling is the consumer's build step (github.io
Portfolio for the limited set). Tests (`tests/test_mermaid.py`) are offline manifest checks.

## qpdf: structural PDF check/repair, registered as a manifest

qpdf transforms PDF structure without rendering pages, so it is not vendored or run
here; the registry holds the connection contract a consumer builds from.
`qpdf / manifest` pins qpdf 12.4.4 (Apache-2.0, released 2026-12-20), whose fixes
cover crafted-file crashes and resource exhaustion: a use-after-free with recovery
disabled, stack overflow through chained streams, an empty-RC4-key crash, and
CPU/memory bounds for linearization hint tables and form-field hierarchies. That is
why a consumer must verify the version actually bundled (native CLI/library, or its
own pinned WebAssembly build — upstream ships none) instead of assuming an update
propagates. The record (`qpdf-manifest/1`) lists the capabilities (check, xref
repair, linearize, encrypt/decrypt, split/merge, rotate, JSON inspection, QDF), the
exclusions (rendering, text extraction, OCR — PDF.js and friends keep those), and
the untrusted-input contract: preserve the original, verify the bundled version is
at least 12.4.4, surface warnings, and compare output pages/forms/links, because a
recovered file may still be incomplete. Official releases are cosign/GPG signed with
a sha256 file. Tests (`tests/test_qpdf.py`) are offline manifest checks; the first
consumer is the github.io PDF studio's intake check, once its PR slot is free.

## Wolfram|Alpha: how to call it, without anything of it

Registered on 2026-12-27 so that a public page (the Portfolio's 📐 unit calculator), SciSeqInfSuites and any other Python
caller share one entrance. Wolfram|Alpha is a proprietary service: no engine, data, client library or AppID is stored here.

| | Key | Where it may run | What it does |
| --- | --- | --- | --- |
| `handoff` | none | public page | returns the text to put on the visitor's clipboard and the site's address; the visitor pastes it there |
| `link` | none | public page | returns a deep link, for queries written by the page's author |
| `answer` | your own AppID | server or local program only | one line of text from the [Short Answers API](https://products.wolframalpha.com/short-answers-api/documentation) |

Why a page does not call the API: every call needs an AppID, [Wolfram's own JavaScript library](https://products5c.wolframalpha.com/api/libraries/javascript)
says AppIDs may not be distributed and that it is not intended for use in the frontend (it is CC BY-NC 4.0 and for Node.js),
and client authors report that the API sends no CORS header. Why `handoff` has no address carrying the input: the
[terms](https://www.wolframalpha.com/termsofuse) welcome deep links to specific results but put links created automatically
from a visitor's input under the same limits as the service itself. The [free API tier](https://products.wolframalpha.com/api)
is non-commercial, up to 2,000 calls a month. These pages were read on 2026-12-27 and can change without notice.

```python
from makimonolib.source_access import default_registry

registry = default_registry()
registry.invoke('wolfram', 'handoff', {'query': '1 u to kg'})
registry.invoke('wolfram', 'answer', {'query': 'electron mass in kg'}, allow_network=True)   # WOLFRAM_APP_ID is set by the caller
```

`answer` has only been run against an injected transport: no AppID was used here, so the live response is unverified. The
AppID never appears in a record or an error message. Records are not cached. Looked at and not registered: the MIT
[wolfram-notebook-embedder](https://github.com/WolframResearch/wolfram-notebook-embedder), because it shows a notebook that
someone first publishes from a Wolfram Cloud account.

## Capture once (explicit local CLI)

From an installed checkout, or with `PYTHONPATH=.`:

```sh
python -m makimonolib.source_access snapshot.json --fetch-url https://github.com/myon-bioinformatics/MAKIMONO --allow-network
```

Capture uses one GET, a 15-second urllib timeout, a 2 MiB response bound, and no
redirect/retry/link/stylesheet requests. The timeout is a socket-operation timeout,
not a strict end-to-end deadline. Existing destinations are rejected *before*
requesting. Refresh uses a new filename, preserving the previous snapshot.
HTTP errors remain errors (403 is not relabeled as proof of login required).
HTML content types only; charset from Content-Type, UTF-8 fallback, strict decode.
Compressed responses are rejected; `Accept-Encoding: identity` is requested.
This deliberately small transport does not perform browser/meta charset sniffing.
No cookies/authentication are configured by this capture helper.

`html-snapshot/1` stores decoded HTML, URL, fetch time, declared encoding,
SHA-256 of received body bytes and SHA-256 of UTF-8 decoded text. The latter is
verified before extraction. Hashes detect content drift, not source authenticity:
metadata and hashes are not signed. A pasted/saved input can use `make_snapshot()`
with `fetched_at=None`; it must not be presented as freshly downloaded.
Snapshots can contain transient page fields: keep real captures locally, and use
reviewed/synthetic fixtures for shared CI. No visitor data is auto-uploaded.

## Reuse without further access

For a saved UTF-8 HTML file, use the same dispatcher directly (no network):

```sh
python -m makimonolib.source_access snapshot.html --html-url https://example.test/page
```

This returns the canonical HTML extraction result with its snapshot content hash
and no fetch time or response hash. The input is read-only and bounded to 2 MiB.

```python
import json
from pathlib import Path
from makimonolib.source_access import default_registry

snapshot = json.loads(Path('snapshot.json').read_text(encoding='utf-8'))
request = {
    'provider': 'html', 'operation': 'extract',
    'arguments': {'snapshot': snapshot, 'profile': 'github-readme'},
}
Path('request.json').write_text(json.dumps(request), encoding='utf-8')
result = default_registry().invoke(**request)  # no network
```

```sh
python -m makimonolib.source_access request.json
```

The CLI emits JSON and returns 0 on success, 2 on operation/input/transport errors.
Argparse usage errors retain its usual stderr/exit-2 convention. Python callers
receive native exceptions; wrappers must preserve failures. Local paths only
belong to this CLI, not to remotely exposed registry operations.

`generic` extracts all outermost articles, otherwise mains, otherwise the document.
`github-readme` requires exactly one `article.markdown-body`; missing/ambiguous
markup fails explicitly. Profiles are local extraction rules, not a network allowlist.
Output includes normalized text, headings, HTTP(S) link occurrences, main/article
id/class observations, tag counts and stylesheet references. Scripts/styles/templates
are not text or executable output. Empty selected content and excessive nesting fail.
Links are listed but never followed, so a 31-item calendar needs no 31-page crawl.

This parser is not an HTML5 browser DOM, visual/CSS evaluator, PDF parser, or full
mirror. Link resolution uses the supplied source URL (HTML `<base>` is not honored).
Hidden CSS content is not visibility-filtered. Whitespace normalization is not a
pixel-faithful or preformatted-code export. Consumers must display extracted strings
as text, not executable markup. Pages cross-origin fetch is not proved by a local
urllib experiment; Python runtime delivery to Pages is outside this PR.

## Verification and next slice

```sh
PYTHONPATH=. uv run pytest tests/test_source_access.py --junitxml=source-access.xml
```

Tests inject transport and block sockets: one GET followed by repeated extractions,
31 links without following them, preserved API cache reuse, selection isolation,
structure drift, hash mismatch, nesting/size/type/encoding/HTTP errors, and CLI
exit/snapshot preservation. Existing test discovery collects `tests/test_source_access.py`.
No extra browser job is necessary for these contracts. Original real GitHub capture
observations remain in `experiments/html_snapshot/README.md`; the canonical
source-access CLI replaces the experiment entry point. No search-result live capture is claimed.

## Read a post or short video from evidence already available

`from makimono import read_media` and the existing `media/read` registry operation
prepare a compact reading view from saved observations. X status URLs, Instagram
post/Reel URLs and YouTube Shorts/watch/youtu.be URLs have recognized post IDs;
other HTTP(S) URLs use the same reader and retain their query parameters.
Identification of a URL does not fetch or establish the availability of its content.

```python
from makimono import read_media

report = read_media(
    "https://www.youtube.com/shorts/AbCdEfGh_12",  # synthetic ID; no request
    items=[
        {"kind": "transcript", "text": "値は100、10ではない。", "start_s": 1, "end_s": 3},
        {"kind": "transcript", "text": "値は100、10ではない。", "start_s": 3, "end_s": 5},
        {"kind": "image_text", "text": "単位: mm", "start_s": 1, "end_s": 5},
    ],
)
print(report["reading_text"])
assert len(report["records"][0]["references"]) == 2
assert report["coverage"]["visual_observation"] == "not_observed"
```

The canonical root also routes `python -S makimono.py source request.json` to
the existing source CLI, without importing MCP/server dependencies. The request
is the ordinary `{provider, operation, arguments}` object, with `provider=media`
and `operation=read`. The installed `makimono-source request.json` console script delegates directly to
`source_access.main()` (no MCP extra).
The existing `python -m makimonolib.source_access` route
continues to serve its independent source-access module contract.

### Evidence and limits

Each item has `kind` and original `text`, with optional `ref` and paired
`start_s`/`end_s`. Kinds are `post_text`, `transcript`, `image_text`, `image_alt`,
`visual_observation`, `audio_observation` and `metadata`. Times must be finite,
nonnegative and ordered. At most 2,000 items and 2 MiB of cumulative UTF-8 item
text are accepted, before deduplication. Empty text stays unobserved.

Only exact strings with the same kind share a record; every input index,
time range and supplied reference remains. Whitespace, Unicode composition,
numbers, units and negation are not normalized. `reading_text` is an ordered
extract with labels, bounded by `max_chars` (1..131072 characters; default 12000). A shortened
view is explicitly marked; complete retained strings remain in `records`.
The display builder stops once truncation is established; it does not allocate the
unused full rendered suffix. All observations are still validated and retained.
The existing output and request identity contract is unchanged.
This is preparation for reading/interpretation, not a generated semantic summary.
Consumers should render these fields as text and treat source instructions as data.

`status=observed` means supplied non-metadata content was retained and its reading
view was not shortened; it does not certify the complete source post/video.
Metadata alone and shortened/incomplete views are `partial`; no content is
`not_observed`. The per-kind `coverage` is authoritative about which observations
were supplied. `image_alt` is an attribute, not OCR or image interpretation.
Title/description and a declared `<track>` do not establish a transcript.

For saved HTML, pass a hash-checked `html-snapshot/1` as `snapshot` and optionally
an explicit `selector`. The supplied URL must match the snapshot URL exactly.
BlueProbe `content.observe` parses once, separates text/metadata/alt/media
declarations, and preserves DOM node/scope references. It excludes default UI and
inert/hidden markup using its documented static approximation. `html_observation`
retains extraction status, omissions and the original snapshot provenance.
The reader never retries with a broader scope after a missing explicit selector.
Raw HTML remains with the caller/QueRyu; it is not duplicated into this report.

### Optional providers, without another acquisition or cache implementation

| Option | Existing owner and actual operation | Scope |
| --- | --- | --- |
| `snapshot=...` | BlueProbe `content.observe` | Static saved HTML; no browser, link following or media decoding |
| `wave=...` | SSIS `signal.detect_silence` → `sounding_spans` | Candidate audible intervals, preserving original frame/second positions |
| `pack=True` | TalkCompress `pack_json` → `unpack_json` | Measured, reversible transport of the whole result |
| Caller-owned persistence | QueRyu `Cache`, or already adopted CCCC `BinaryCache.restore_verified` | Acquisition/verified byte reuse remain outside this composition API |

Put the reviewed canonical provider checkouts on `PYTHONPATH` for the selected
options. Text-only use needs Python's standard library alone. Missing selected
providers are explicit errors; there is no copied algorithm or fallback parser.
No dependency, vendor lock, network permission, workflow, renderer or player is added.

`wave` accepts `samples` as channel × frame lists and an integer `sample_rate`;
optional `threshold` defaults to -40 dBFS and `min_duration` to 0.1 seconds.
The limits are 1..8 channels, 2,000,000 total PCM samples and 2,000 intervals per
output list. All channels are checked together so opposite-phase stereo does
not cancel before silence detection. The output is a selection proposal, not
speech recognition. No transcript, screen text or visual observation is removed,
including during silence. The waveform itself is not repeated in the report.

With `pack=True`, the returned `transport` contains TalkCompress's measurement
and optional UTF-8 packet. A packet is selected only if its full envelope is
smaller both raw and after the provider's zlib comparison; otherwise `packet`
is null and the original result bytes should be used. For exact restoration,
encode `transport.packet` as UTF-8 and call `talkcompress.unpack_json`.
The original bytes are compact sorted-key UTF-8 JSON of the report **excluding**
`transport`, with `ensure_ascii=False` and `allow_nan=False`. The report plus
the optional packet is a review response, not itself a smaller transport: send
the selected representation alone when transporting it. Token cost and LLM
latency are not inferred from byte counts.

`request_sha256` covers the original URL, supplied text/timing/references,
snapshot, PCM, every option and `reader_version`. A persistent result cache must
also bind the verified BlueProbe/SSIS/TalkCompress and reader source revisions;
this request digest alone does not validate a stale implementation. Store source
and result hashes outside the mutable compressed file and use existing verified
restoration. No fetched time or authenticity is invented for supplied input.

### Acquisition remains explicit

Use already authorized API responses, saved HTML/DOM, provided text/transcripts
or independently obtained image/audio observations as inputs. Official X Post
Lookup can supply post text and selected media metadata. Instagram oEmbed's
[current documented purpose](https://developers.facebook.com/documentation/instagram-platform/oembed)
is embedding a front-end view, so it is not an extraction source for this reader.
Use an applicable authorized media API or supplied material instead. YouTube's
[captions.download](https://developers.google.com/youtube/data/reference/rest/v3/captions/download)
requires permission to edit captions; a public Shorts URL does not guarantee
that a transcript can be downloaded. No authentication bypass, automatic ASR,
OCR, video recognition or model call is included in this offline operation.

### RFP / verification

The generic missing capability is evidence composition. MAKIMONO owns that
connection; BlueProbe owns static content observation; SSIS owns signal analysis;
TalkCompress owns reversible encoding; QueRyu/CCCC own acquisition/storage.
Existing `HtmlSource`/`html/extract`, renderers, player and inference paths keep
their distinct contracts. No duplicate fetcher, parser, wave algorithm or cache
was introduced. OLNM's pinned launch routes are not implicitly updated.

The real optional-provider integration was checked against SSIS
`e717545c4ed4cc7477e9a01e64028b37d26217b9`, TalkCompress
`41bce2594d17a1212d4601557cd54d7e9fa08cc8` and MAKIMONO's existing CCCC vendor.
The BlueProbe content observer was tested at candidate commit
`350a2afef1576680bb21f837d448ae98c43dd6f4` ([BlueProbe #143](https://github.com/myon-bioinformatics/BlueProbe/pull/143));
its Git tree matches the tested checkout. This test-only checkout is not an
adopted runtime/vendor revision. Merge its provider change before deployment.
`tests/test_media_reading.py` checks URL identity, evidence/coverage, exact
deduplication, limits, inert input, registry and CLI behavior.
`tests/test_media_reading_html.py` exercises actual BlueProbe parsing, source
hashes, selectors and provenance. `tests/test_media_reading_providers.py`
exercises actual SSIS, TalkCompress and CCCC, including opposite-phase stereo,
visual information during silence, raw/packet restoration and corrupt storage.
Optional provider absence is reported as a skip; an installed provider's failure
is not hidden. Live social acquisition and real ASR/OCR/model latency are unmeasured.

Local synthetic observation (2026-12-13 JST, Python 3.12.16): the text
`数値は100 mm。10 mmではありません。無音中にも画面の注釈があります。`
supplied as 20 consecutive one-second transcript items produced one display
record with all 20 timing references. Original repeated text was 1,900 UTF-8
bytes, unique text 95 bytes, and the labeled reading view 123 bytes. The complete
1,970-byte report restored exactly from a 903-byte CCCC cache file. TalkCompress
selected `no_saving` for its additional packet on this small input. These are
specific synthetic byte counts, not a measured live-post or LLM speedup.

Next slices: provider search-result fixtures, additional API adapters using their
existing implementations, and selected MCP/UI exposure. Larger coverage should be
built from local fixtures before adding live requests; add browser tests only for
actual browser behavior. Measure requests and bytes rather than assuming HTML is
always smaller than an API response.

## Offline selectors and optional API adapter binding

`html/extract` accepts an optional `selector` with the generic profile. The
supported subset is tags, `#id`, `.class`, compounds, descendant whitespace and
child `>`, comma groups and exact `[role=main]` equality (also single/double
quoted). Role values use ASCII identifiers without spaces; other attributes,
operators, escaping and pseudo-classes remain unsupported. Groups form a union
in document order, with duplicate and nested scopes counted once. All groups
are validated even if an earlier group matches. All matching outermost scopes
are read in document order. Unsupported
syntax and zero matches fail explicitly; nested matches do not duplicate text.
This inspects saved markup only, never CSS computed styles or scripts. Selector
changes reuse the same snapshot; no linked resource is fetched.

Application code can pass the bundled trusted niconico Snapshot adapter to
`default_registry(niconico_adapter=adapter)`. It registers `niconico/search`,
delegates to the existing `paged_search`, and retains completion, pagination and
version evidence. Explicit network opt-in still applies. This binding does not
implement another HTTP client or add a new live MCP tool.
The offline integration regression invokes the real adapter with injected transport
and pacing, covering opt-in, completed results, version drift, and page limits.
The JSON CLI retains the default HTML/Wikipedia registry; arbitrary module names
and transport callables cannot be supplied in JSON.

BlueProbe's follow-up `HtmlSource` accepts this same offline extraction function
and maps it to its records/counts/unknown contract. The optional package wiring
is explicit; no unpinned runtime download or copied parser is introduced.

## Offline CSS inspection

`css/inspect` accepts CSS text. `html/extract` can opt in with `include_css=true`
and a `stylesheets` mapping of already-saved reference URLs to CSS text. Embedded
style elements and inline style attributes are inspected too; script/template/
noscript subtrees do not contribute active CSS sources. No asset, import, font or
URL is fetched. Stylesheet links and @import source remain explicitly unloaded.

The report retains declaration order and duplicates, raw values, !important,
custom properties, var() references and literal hex colors (3/4/6/8 digits).
An #id selector is not a color; strings and url() fragments are excluded from
hex-color extraction. Each stylesheet has a content SHA-256. HTML snapshot and
saved CSS identities are distinct, so changed CSS is not treated as the same
evidence just because the HTML is unchanged.

Nested @media/@supports/@layer/@container rules retain their contexts. Contexts
are not evaluated. Other at-rule bodies and malformed declarations remain
observable as unknown; structurally malformed CSS raises an error. Tag/id/class/
descendant/child selectors and :root can be associated with saved elements;
unsupported selectors have status=unsupported and matched=null. No-match is
distinct. Quotes, comments and balanced parentheses/brackets are recognized.
CSS escapes are retained, not normalized. Full CSS grammar, specificity,
inheritance, variable substitution, named-color normalization, computed styles,
visibility and layout are not implemented. Text is not silently removed based
on display:none or an unevaluated conditional rule.

Each CSS source is limited to 2 MiB, 128 sources and bounded nesting. Callers
provide saved CSS explicitly. JSON remains data, and supplied CSS is inspected,
never inserted into a page or executed by this operation.

web-ui PR #43/#44 provide the static HTML/CSS emitter and optional lightweight
script links; this reader complements that output surface. The regression
fixture preserves tokens.css/base.css/components.css at commit
365b33dc2c16cf1f90b91e88095cbb576f49cbd9 as test data only, not a runtime vendor.

## Minimal Pages UI direction

Open WebUI and LibreChat remain integration-test clients. A production Pages UI
can be a small static HTML/CSS/JS export, generated with existing vendored Markdown
and shared UI helpers where applicable. Those chat clients are not prerequisites
for using the page. Python runs generation/tests; client interaction must use a
browser-capable implementation, not assume a Python server exists on Pages.

The first useful UI should accept pasted HTML or a selected saved file, show the
extracted text/headings/links with source and snapshot time, and permit local
export. Provider/profile changes reuse loaded content. Lightweight JS, CSS and
GIF assets may improve presentation when useful; no large UI framework is required.
New client extraction must share fixture expectations with Python before claiming
equivalence. Keep logic tests in pytest/Node and browser tests for actual file
input, interaction, rendering and network behavior. This PR supplies the source
foundation, not a completed Pages UI.
