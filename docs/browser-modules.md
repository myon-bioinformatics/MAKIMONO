# Optional browser modules

MAKIMONO provides the build-time connection to original browser modules, not
their engines. Nothing is loaded by the default Python package or generated
into Git. The build uses the existing Tone.js/esbuild dependency snapshot from
[PSWB's studio-audio recipe](https://github.com/myon-bioinformatics/PySaiyanWeBoo/tree/a13b029d159bc381e8fea7b4c0ab09d3f5c9834c/tools/build/studio-audio).
The exact ExcelJS npm release is the one in
[Ironmate's existing lock](https://github.com/myon-bioinformatics/Ironmate/blob/83e3466785ea9408de9ffa755b8183341b092abc/package-lock.json).
Ironmate's native OOXML implementation and Node ExcelJS oracle remain there.

## Handwritten number input (CPU, optional)

`kana-power-number` bundles only the four original form-recognition modules of
[Kana Power Context](https://github.com/tsuyoshi-otake/kana-power-context/tree/68e701e70dee8042fdd3ac5bb34bc07bdd3331f5).
The provider explicitly licenses its own code and embedded form weights under
Apache-2.0; the original LICENSE.txt and NOTICE.txt travel with the build.
The selected ESM closure is 50,012 original bytes; the Japanese OCR model,
training datasets, fonts, language model and camera are not acquired.
Call `readLatin(ink, width, height, box, "number")` with a local binary ink mask.
A result is a candidate, not a verified expression or a calibrated probability.
Synthetic path fixtures read all ten single digits, but decimal points can
be confused with commas; use an editable candidate and explicit confirmation
before handing the result to the existing calculator. No handwritten accuracy
or real-device benchmark is claimed. BTK should compare input against an
independent expected string, not treat the recognizer response as ground truth.

## Japanese single-glyph reading (optional CPU/WASM)

The separate `kana-power-single` folder adopts only the 15 inference-and-notice
files from the same pinned [Kana Power Context single-character SDK](https://github.com/tsuyoshi-otake/kana-power-context/tree/68e701e70dee8042fdd3ac5bb34bc07bdd3331f5).
The original image-only model is 886,795 bytes; the selected assets total
955,092 bytes including LICENSE and NOTICE. The common asset-folder recipe
keeps the upstream relative Worker, WebAssembly and model paths; the
published `kana-power-single.LICENSE.txt` contains both notices. No fonts,
reference images, datasets, context/A4 models or camera code are adopted.
It uses local CPU/WebAssembly SIMD and receives one cropped Canvas/ImageData.
Import `./kana-power-single/single.js` only on explicit Japanese recognition,
then call `recognize(canvas, {mode: "single"})`. The existing numeric module
remains independent. No automatic confirmation: candidate lists can include
visually similar characters; a five-glyph synthetic local smoke test is not
an accuracy benchmark or camera/air-writing validation.

## Hand points on the device (`hand-landmarker`)

The `hand-landmarker` folder (19 MB) is [MediaPipe Tasks Vision 0.10.35](https://www.npmjs.com/package/@mediapipe/tasks-vision/v/0.10.35)
(Apache-2.0) with its WebAssembly and Google's versioned Hand Landmarker weights, each pinned by hash. It turns one picture
into 21 points per hand and a confidence. Load it only after an explicit press, hand it the two WebAssembly addresses and the
weights from this folder, and pass the points on through PySaiyanWeBoo's `trackedHand`; keep no frame.

The release is held back on purpose. 1.5.0 posts usage metrics to `odml.pa.googleapis.com` every minute and its options cannot
turn that off; the 0.10.35 bundle holds no address of its own. `test_hand_landmarker_browser` runs it with every other address
refused. Moving the pin means reading the new bundle for such a request first.

## Body points on the device (`pose-landmarker`)

The `pose-landmarker` folder (about 17 MB) is the same held-back MediaPipe Tasks Vision 0.10.35 (Apache-2.0) with its
WebAssembly and Google's versioned Pose Landmarker Lite weights, each pinned by hash. It turns one picture into 33 body
points with visibility, plus 3-dimensional world points. Load it only after an explicit press, hand it the two
WebAssembly addresses and the weights from this folder, and pass the points on in the same normalised sample shape as
the hand points; keep no frame. `test_pose_landmarker_browser` runs it with every other address refused, on the
provider's own test picture and on an empty frame. No real camera, phone or accuracy claim is made here.

## QR codes: make, read, and a preset dictionary (`qr`)

`qr` bundles three small libraries into one `qr.mjs` (71 KB, 29 KB gzip):
[qrcode-generator 2.0.4](https://github.com/kazuhikoarase/qrcode-generator) (MIT) writes,
[qr 0.7.3](https://github.com/paulmillr/qr) (MIT or Apache-2.0) reads, and
[fflate 0.8.3](https://github.com/101arrowz/fflate) (MIT) deflates with a preset dictionary, which the browser's
`CompressionStream` does not take.

- `qrMatrix([[text, "Byte"], [digits, "Numeric"]])` → the modules, a string of `0` and `1` a row, or `null` when no version holds it. Drawing
  them is DRAgoWing's (`qr_svg`, and `QR_SVG_JS` for a page). Segments mix modes in one
  code, so an address can be followed by digits, which take 10 bits for three. Level L.
- `readQR(imageData)` → the text, or `null`. The caller owns the camera, the photo and the consent; nothing is sent.
- `locateQR(imageData, expected)` → normalized center `{x,y}` or `null`, only for a successfully decoded exact paired
  token `local-marker:<32 lowercase hex digits>`. A caller generates the token anew for its explicitly enabled
  local tracking session; no decoded text, image or arbitrary QR is returned as tracking data. This is a marker
  position, not hand/face recognition; the caller owns camera lifetimes and loss/cancel handling.
- `zlibSync(bytes, {dictionary})` / `unzlibSync(bytes, {dictionary})`: the same stream as Python's `zlib.compressobj(zdict=…)`.

Compared on simulated camera frames (1280×960, tilt, blur, noise; 27 random frames a version): the reader read 21 to 26 of 27 up to
version 30 and 17 of 27 at version 40. In a smaller run of 42 frames it read 38 and jsQR (46 KB gzip) 16; zxing-wasm needs a
958 KB engine. No real camera was measured.

## Lossless pixel export: QOI (CPU only)

The optional `qoi` recipe builds `qoi.mjs` from the original [qoijs 1.0.0 encoder](https://github.com/kchapelier/qoijs/blob/1796db56e18bfe6787b92f0b696bc0aa9e9b4566/src/encode.js)
and ships its [MIT notice](https://github.com/kchapelier/qoijs/blob/1796db56e18bfe6787b92f0b696bc0aa9e9b4566/LICENSE).
`encodeQoiRgba(bytes, width, height, colorspace = 0)` accepts exact four-byte RGBA pixels, caps output inputs at 16 Mi pixels, and returns a `Uint8Array`.
It needs neither a GPU nor model weights. It adds no file importer and does not
extend QOI to carry palette indices, layer names, or other editable project data.
Keep the editable original (e.g. Pixel Grid JSON); PNG remains the general
export. QOI is an optional flat pixel export, not a way to reconstruct missing detail.

Build only this recipe: `python -S tools/build/browser-modules/build.py qoi /tmp/qoi --adopt-tool /path/to/js_adopt.py`.
In a local check with Pillow 13.0.0 as an independent decoder, the London
dragon at 20×15 px preserved every RGBA byte: QOI 222 bytes, optimized indexed
PNG 222 bytes, and optimized RGBA PNG 339 bytes. A synthetic 128×128 px
repeating-color case was 16,409 bytes in QOI versus 325 bytes in PNG. These are
fixture sizes, not general compression or speed guarantees.

[Jasna's licensing at the reviewed commit](https://github.com/Kruk2/jasna/blob/187a28a1a68727ddc6b2ba2a5ab7f3bee08acdef/LICENSING.md):
the default application code is AGPL-3.0-only; third-party models and weights
have separate terms. No Jasna source, models, or runtime are used in this recipe.
Jasna's crop/paste and mask-blending pipeline may inform comparisons but
does not itself give lossless inversion of downsampled or obscured pixels.

## CPU geometry and fitting from the December character posts

These optional recipes keep logic that already runs on the CPU. They do not
load Humanoit's editor, Companion, character assets, the Press It All scene,
or ThreadFit's studio page. Three.js, WebGL and the baked press archives stay
with those applications. GNM's own browser widgets are the depiction recipes
below. Linear-basis projection and regularized least squares
are math, owned by PythDRagoras, not a browser recipe here.

| Recipe | Pinned source | Output and scope |
| --- | --- | --- |
| `threadfit-patterns` | [ThreadFit `Patterns.js`](https://github.com/ycwdjb599-hub/ThreadFit/blob/86bfe66fdc68c14f5b1c242f3240ece11d40c523/ThreadFit/cut/Patterns.js), MIT | `threadfit-patterns.mjs`; `patternSet` and `reflections` for closed garment contours. The classic script is unchanged except for the export line. |
| `threadfit-cut` | [ThreadFit `Cut.wasm`](https://github.com/ycwdjb599-hub/ThreadFit/blob/86bfe66fdc68c14f5b1c242f3240ece11d40c523/ThreadFit/cut/Cut.wasm), MIT | `threadfit-cut.mjs`; `openCut()` instantiates the pinned cutter and solver. The module supplies the declared `random_get` import. |
| `humanoit-mesh` | [Humanoit `src/math/mesh.js`](https://github.com/azakhary/humanoit/blob/46c4ab2ffd7d3ec9fb8859bbae155c776b5c1bde/src/math/mesh.js), MIT | `humanoit-mesh.mjs`, unchanged; vertex normals, index expansion, topology and four-weight skin packing. |
| `press-codecs` | [Press It All `orbit/src/codecs.js`](https://github.com/saturndec/press-it-all/blob/0222730d7a5d45782456402f1bf8065ee546bfa5/orbit/src/codecs.js), MIT | `press-codecs.mjs`, unchanged; `tableInfo` and `decodePacket` undo the archive transforms. |
| `gnm-sec5` | [GNM `docs/head/assets/sec5_widget.js`](https://github.com/google/GNM/blob/90ba15b0d4ab97c32414a363463f66e8e9215b18/docs/head/assets/sec5_widget.js), Apache-2.0 | `gnm-sec5.mjs`; `mount`, `GNMSolver`, `unpackModelData`, `eulerYXZToAxisAngle`. The caller supplies Three.js r134, `OrbitControls`, and `modelData`. |
| `gnm-sec3` | [GNM `docs/head/assets/sec3_widget.js`](https://github.com/google/GNM/blob/90ba15b0d4ab97c32414a363463f66e8e9215b18/docs/head/assets/sec3_widget.js), Apache-2.0 | `gnm-sec3.mjs`; `mount` and `PARTS_SPEC` for the anatomical breakdown. The entry replaces the classic script's `this` with `globalThis`, because an ES module's `this` is undefined. Same caller-supplied Three.js and model data. |

GNM depiction in this repository is those two widgets. Mitsuba and pyrender stay with GNM. `gnm_data.js` is published from the `website-assets` release tarball, not from the git tree, so the recipe does not vendor the model. The pinned `three` recipe is a later Three.js build and is not the r134 global these widgets expect.

```sh
for name in threadfit-patterns threadfit-cut humanoit-mesh press-codecs gnm-sec5 gnm-sec3; do
  python -S tools/build/browser-modules/build.py "$name" /tmp/assets --plan
  python -S tools/build/browser-modules/build.py "$name" /tmp/assets --adopt-tool "$JS_ADOPT"
done
```

## Summoning cost: inspect before acquisition

The summoning cost (口寄せの術コスト) is a **decision aid**, not a new energy unit
or automatic install policy. Prefer a native browser API or an already available
provider satisfying the same capability. A small module does not make a heavy
model lightweight. Inspect the existing recipe and build receipt **without
acquiring, building, importing or running the provider**:

```sh
python -S tools/build/browser-modules/build.py three /tmp/assets --plan
python -S tools/build/browser-modules/build.py sculta /tmp/assets --plan
python -S tools/build/browser-modules/build.py instantmesh /tmp/assets --plan
# Example budget and hypothetical warm-operation estimate, not a measured Three.js result:
python -S tools/build/browser-modules/build.py three /tmp/assets --plan \
  --max-bytes 2000000 --max-joules 10 --estimated-joules 5 \
  --estimate-basis "scenario: incremental 20 W for 0.25 s, warm CPU, one operation"
```

| Route | Meaning | Typical cases |
| --- | --- | --- |
| `esm` | Module recipe available; assess the actual workload | Three.js core, Three.js WebGPU, optional WebGPU connection, Shiki, fflate, Aseprite Canvas helper |
| `esm-plus-assets` | A module alone does not provide the entire capability | Sculta, Recast, PSD2Live playback, DuckDB, Transformers, PixelSprite inference |
| `esm-job-only` | ESM prepares a job; actual execution is external | FormFrame |
| `asset-only` | Separate asset folder; not a standalone ESM | ONNX Runtime Web engine, DuckDB engine, sampled audio |
| `no-esm-recipe` | No recipe registered in this builder (not proof of impossibility upstream) | InstantMesh, Make-It-Animatable, Blender, Matsynth, PhysFauna |

The JSON `decision` is `within-budget` (both caller-provided limits satisfied by
reported module bytes and the caller-supplied energy estimate), `review`
(missing/over-budget evidence or extra runtime/assets), or `no-standalone-esm`.
It is advisory, not permission to execute, redistribute or upload.
Raw/gzip bytes come from the existing `*.build.json` in the explicitly
provided directory; a missing receipt is `null`, not zero. A receipt reports a
previous build, not proof of current file integrity, startup time or memory.
Module bytes exclude companion assets and caller data; folder raw bytes sum
reported files and gzip is unavailable unless every file reports it. Compare the
complete selected artifact closure, including optional samples when used.
Do not add a second catalog or repeat acquisition just to compute this view.
Known native providers (`matsynth`, `physfauna`, `instantmesh`,
`make-it-animatable`, `make-it-animatable-v2`) keep the same no-ESM
decision but return a `native_provider` record from this planner. It
specifies source identity, original CLI/exports, source-license and
asset/checkpoint boundaries. Unknown names do not return this record.
It is read-only, with no dependency installation, weight acquisition or
execution. Use original callable mechanisms in separately provisioned
environments; no wrapper runtime is necessary.

Keep these observation dimensions distinct:

- **Acquisition**: cold download/installation and retained raw/compressed bytes;
  warm local cache is a separate case (QueRyu/js_adopt, CCCC).
- **Initialization**: import, Worker/WASM startup, model load, peak RAM/VRAM.
- **Operation**: workload/input size, CPU and wall seconds, peak RAM/VRAM,
  quality, and optional energy for that scope. Use yourself for available
  environment/resource observations, BTK for browser evidence, SakAnalytics
  for comparison and Aoi for integrated evidence. Do not add an observer or
  energy calculator to MAKIMONO.
- **Energy**: measured joules require a documented physical measurement
  boundary; an estimate must state power/time basis, hardware, workload and
  scope (cold/warm, one operation or a session).
  [NagoyAction's existing CI estimator](https://github.com/myon-bioinformatics/NagoyAction/blob/386c10d7c9d1100d7fec6cf7bcacb27abb635001/README.md)
  is for the specified CI runner/time basis only, not a GPU or local PC
  measurement. Pass an externally established estimate and its basis to
  `--estimated-joules` and `--estimate-basis`. Unknown joules remain null.
  Never convert bytes directly to joules, add overlapping CPU/wall estimates
  or use an estimate to claim hardware fit.

For scale intuition these **hypothetical** incremental-power scenarios are
arithmetic examples using power × duration, not provider benchmarks or default
thresholds:

| Scenario | Assumed incremental power | Assumed duration | Estimated energy |
| --- | ---: | ---: | ---: |
| Small already-loaded operation | 20 W | 0.05–0.5 s | 1–10 J |
| Initialization/conversion | 50 W | 1–10 s | 50–500 J |
| Local GPU inference | 150 W | 10–60 s | 1,500–9,000 J |

A 333.2 MB compressed Windows bpy 4.3.0 download
([PyPI file metadata](https://pypi.org/project/bpy/4.3.0/#files)) and a small
ESM have very different acquisition costs, but execution joules cannot be
inferred from their byte counts. Choose budgets for the consuming environment;
record representative workload observations before assigning provider-specific
energy estimates. No global arbitrary weights or fake measured values.

### Near-zero marginal reuse: OLNM and existing local providers

[OneLaunchNumerousModules (OLNM)](https://github.com/myon-bioinformatics/OneLaunchNumerousModules)
is a distinct **local standard-library Python route**, not a heavy external
engine. Its canonical [single file](https://github.com/myon-bioinformatics/OneLaunchNumerousModules/blob/82fe9f1f67bc6a724fe6a66c7c86d797477e9763/olnm.py)
requires no additional runtime Python packages
([project metadata](https://github.com/myon-bioinformatics/OneLaunchNumerousModules/blob/82fe9f1f67bc6a724fe6a66c7c86d797477e9763/pyproject.toml)).
If the verified file and Python are already present, incremental acquisition,
install and dependency cost for its own local operations is effectively zero;
a new process and its work still consume time and energy.

A local copy of that exact Git blob (`fce07d69bdcf967bb83c9e13d1f43ee083dad748`)
was checked on 2026-12-16. It is 191,287 UTF-8 bytes (59,340 gzip bytes, Python
gzip default level, mtime=0); SHA-256
`6fbcada92eab8eb48ab063d42badebf1d27a814eef98890c5f019b09be10ce5b`.
Linux x86-64, Python 3.12.16, isolated temporary HOME/OLNM_HOME/DIAL_FILE,
`python -I -S -B`, 20 samples per command after one warm-up, rotating case
order; fresh Python process per sample, local warm file cache, stdout/stderr
captured. All returned zero, calculator returned 42 and HOME remained empty.

| Local invocation | Median wall ms | Median child CPU ms |
| --- | ---: | ---: |
| Python baseline (`-c pass`) | 10.986 | 10.575 |
| `olnm.py --help` | 62.749 | 62.299 |
| `olnm.py ls git` | 62.967 | 62.443 |
| `olnm.py show gp` | 62.757 | 62.203 |
| `olnm.py calc 6 mul 7` | 75.913 | 75.545 |
| `olnm.py tools uv` | 62.210 | 61.857 |

The 20 W hypothetical incremental-power scenario would be about 1.24–1.52 J
for these OLNM invocations including process startup (not measured electrical
energy or a ranking of different hardware). An already imported function,
network fetch, uv tool setup, Node, Git, delegated specialist or CI workflow
has a different boundary; do not assign this local-launcher estimate to it.
OLNM's existing commands can delegate to pinned sibling tools; some install
or fetch on first use, so a warm invocation is not a cold acquisition result.

For all 29 other active sibling repositories, check OLNM's actual `ls`,
`show`, `tools`, `doctor` and applicable command catalog before adding a
duplicated shell helper, launcher, command discovery, environment setup or
one-command documentation. Reuse an existing pinned/local entry when it
removes work; direct specialist APIs/CLIs remain preferable when an extra
process adds no value. This is a first-choice candidate, not a mandatory
runtime dependency or a target to inflate consumer counts. A browser-only
`--plan olnm` correctly returns `no-esm-recipe`; that says nothing about
the low-cost Python route. Do not force a Python launcher's ESM conversion.


### Native Python bytecode: reuse before adding a cache

CPython already caches imported modules in `__pycache__`. The shared
[parent `py_launch.cjs` named-call path](https://github.com/myon-bioinformatics/myon-bioinformatics/blob/e2b11ba684028ffcb81ca68b777b139192038b59/tools/py_launch.cjs)
uses `spec.loader.exec_module`; OLNM's checkout console uses
`importlib.import_module`. Both can use native bytecode when the ordinary
cache path is writable and the source is unchanged. Direct
`python script.py`/the main file and already-imported modules do not gain
this saving. The cache skips parsing/compilation, not module initialization,
function execution, model inference or acquisition.

**Use the native cache first.** For an explicitly prepared, trusted local
checkout, CPython's existing command can precompile only a measured candidate:

```sh
python -I -S -m compileall -q --invalidation-mode checked-hash makimonolib/pyodide.py
```

This is an example of the mechanism, not a requirement to precompile the small
Pyodide source generator. `-B` prevents new bytecode writes, not reads. Keep
`__pycache__` and `*.pyc` ignored, outside Git, vendor manifests, wheels/sdists
and public asset stores; do not make the cache part of the source contract.
The accepted source still exists and is authoritative.

For a **separately staged, trusted** cache between processes/workspaces, CCCC's
existing [BinaryCache.restore_verified](https://github.com/myon-bioinformatics/CaChereCyCle/blob/4bca516513f8d73b4b2e4194a2557d774f738a0a/cccc.py)
can retain the bytes. Bind the requested artifact to the approved source
SHA-256, interpreter identity/version and magic/cache tag, optimization
level, checked-hash invalidation mode, and independent expected bytecode
SHA-256 and size. If retaining the CCZ receipt, also check the stored digest
and size. Verify before materializing into a private native cache path. A
missing, foreign or invalid candidate must not execute: reject or recompile
the verified source. A byte-integrity receipt alone does not make arbitrary
bytecode trustworthy. Never accept an untrusted executable bytecode upload
or disable source validation. Do not add a second cache, store it in public
`store.jsonl`, or transfer it between Python 3.12/3.15 merely because the
source is equivalent.

#### Local comparison, 2026-12-17 (JST)

Measured CPython 3.12.16, Linux x86-64, optimization 0, cache tag
`cpython-312`, magic `cb0d0d0a`, no site packages. Input Git blobs:
[CCCC](https://github.com/myon-bioinformatics/CaChereCyCle/blob/4bca516513f8d73b4b2e4194a2557d774f738a0a/cccc.py)
`38f4c7e3b480768b22355f7f0abfb76ea6b1ee7c`,
[Pyodide source generator](https://github.com/myon-bioinformatics/MAKIMONO/blob/8e9c22b3fd62d218c26ac9f193f46ccb2b6951d4/makimonolib/pyodide.py)
`84566008df2bc454cdd11b9b0e7ab0966dd12594`,
[OLNM](https://github.com/myon-bioinformatics/OneLaunchNumerousModules/blob/5429fb1a612dab1aa82d44281e05d001d2045560/olnm.py)
`75e637e660ebe619cd67ac9001511ce6207296de`,
[locked Markdown](https://github.com/myon-bioinformatics/MAKIMONO/blob/8e9c22b3fd62d218c26ac9f193f46ccb2b6951d4/vendor/markdown.py)
`b2dbaa32b2f97afb1d3d1ebd4443a54d32a54681`.
Exact Git blobs checked, copied into a private temporary directory. One
warm-up and 15 fresh `python -I -S -B` processes per mode in rotating order,
warm OS/stdlib file cache; `cold` means no target bytecode, not a network or
disk cold start. Child CPU/peak RSS observed by
[yourself.process_usage](https://github.com/myon-bioinformatics/yourself/blob/2e1bd30672b54863d3c62fb9fa51dfc8ead8688f/yourself.py)
in the child; the observer runs in every mode. CPU includes interpreter and
observer; wall includes startup, import and one tiny representative call.
The CCCC total additionally includes reading/validating the already-existing
CCZ and writing the verified pyc in a parent that has already imported
CCCC (no network, cache acquisition or new CCCC process).

| Provider / actual call | No target pyc wall ms | Native pyc wall ms | Verified CCZ restore + wall ms | Native / cold CPU ms | Child peak RSS MiB (all modes) |
| --- | ---: | ---: | ---: | ---: | ---: |
| CCCC spell/unspell | 82.042 | 63.151 | 63.269 | 54.427 / 72.444 | 23.83 |
| Pyodide source generator (not WASM) | 44.376 | 42.720 | 42.336 | 36.245 / 37.803 | 23.83 |
| OLNM calculator (module API, not direct CLI) | 65.036 | 50.982 | 52.404 | 43.202 / 57.277 | 24.04 |
| Markdown HTML conversion | 249.753 | 163.354 | 168.342 | 143.543 / 224.718 | 39.55 |

Outputs matched across all 45 invocations per provider (roundtrip bytes,
generated Worker source hash, 42, and identical HTML). Import-only medians
were respectively 34.557 → 17.098, 1.605 → 0.122, 21.268 → 7.195,
191.304 → 105.978 ms. A wrong independent expected digest was rejected for
every provider. These timings are observations, not CI pass thresholds.
Reported RSS is the median lifetime individual child peak (the observer and
parent baseline affect it), not aggregate RAM or a browser memory claim.

| Provider | Source B | Source CCZ B | pyc B | pyc CCZ B | Checked-hash compile ms (one observation) | CCZ store ms (one observation) | Restore ms (median) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CCCC | 68,965 | 20,619 | 100,570 | 48,240 | 12.709 | 4.834 | 1.039 |
| Pyodide source generator | 6,625 | 2,862 | 7,750 | 3,854 | 2.342 | 1.027 | 0.275 |
| OLNM | 200,659 | 62,347 | 225,485 | 85,557 | 20.625 | 11.693 | 1.902 |
| Markdown | 361,528 | 98,455 | 464,992 | 202,861 | 153.064 | 24.622 | 4.317 |

CCZ reduces the retained bytecode size but is larger than the independently
compressed source, and restore adds CPU/I/O. At a **hypothetical** 20 W
incremental local power and for the measured whole-child wall scope, native
cache savings per invocation would be approximately 0.378 J (CCCC), 0.033 J
(Pyodide source generator), 0.281 J (OLNM) and 1.728 J (Markdown).
These are not metered energy or an application of NagoyAction's CI-runner
estimator to a local PC. Actual joules remain unknown. The one-off
compile/store cost and repeated reuse frequency matter; a one-shot CLI
should normally just compile/import as usual.

**Decision:** native cache has the strongest repeated-import benefit in
Markdown, then CCCC/OLNM; do not persist the small source generator merely
because its import duration decreases. No new automatic CCZ materialization
or globally shared pyc store is justified over the already available native
cache. A measured cross-workspace benefit could justify explicit verified
restore of a prepared candidate later. Actual Pyodide boot, browser storage,
runtime compatibility and CI cache transfer overhead remain unmeasured:
reuse a running Worker as the first optimization instead. The regression
checks the real source generator with native and verified CCCC-restored
bytecode and stale-source rejection, without relying on timing or starting
a second Python engine.

## Pyodide room composition

`makimono.python_room_source()` is the canonical source of the browser
Python room. It owns Pyodide loading, source installation, module import,
keyword calls, shared boot, explicit recovery and Worker/Blob cleanup. PSWB
owns generic `startTask`/`workerClient` transport and the lab/chat DOM. The
room uses the caller's `workerClient` binding, without importing a UI package
or keeping a second implementation of the transport.

```python
from makimono import entry_module
from makimono import python_room_source

source = entry_module(
    {"./vendor/pswb/js/async-task.js": ("workerClient",)},
    python_room_source(),
)
```

This generates a module exporting `PYTHON_ROOM` and `pythonRoom`. Generation
uses only Python's standard library. Importing the generated module starts no
engine: `room.boot()` starts one module Worker; `room.call()` requires a
successful boot. A lost Worker rejects pending work and notifies `onLost` once.
The next explicit boot creates a fresh room; commands are never replayed.
`room.close()` releases the Worker without reporting a spontaneous loss.

PSWB calls the canonical source when composing a `pylab` or Python-backed chat.
Its `pswlib.browser.python_room_source(module_base=...)` combines this body
with an imported shared transport, or inlines that transport when `module_base`
is absent. The host owns runtime/source URLs and serving the matching assets.
Ordinary HTML generation and `write_js()` do not load this optional assembly.
The old Python exports from PSWB's `async-task.js` are removed; that asset
contains only generic browser task/Worker transport.

The provider was moved from PSWB revision
`add9ef878099ac3c52e73af545294e6bd45937c3`. PSWB distributes a byte-identical,
SHA-locked copy and its license rather than maintaining a second runtime.
Lifecycle regressions live in `tests/test_pyodide.py`; UI integration and
browser/BFCache coverage remain with PSWB and the consuming Portfolio.

### NumPy in the browser: Pyodide's own build

NumPy has no ESM distribution of its own; the browser route is the official
Pyodide distribution (native ESM `pyodide.mjs` plus its NumPy package). No
NumPy bundle is built here, and the stdlib `numpy_min` stand-in is retired
fleet-wide. Ask the room for the package; it is loaded from the same `runtime`
folder before your sources are imported:

```js
const room = pythonRoom({runtime: "./pyodide/", sources: ["./shared.json", "./py.json"], module: "calc", packages: ["numpy"]});
await room.boot();   // Pyodide, then numpy, then the sources; nothing starts before boot()
```

`sources` is one bundle URL or several in order: shared bundles first, the
tool's own last, a later file replacing an earlier one, so tools share one
copy of common modules instead of each shipping its own. `packages` defaults
to `[]`; the names are Pyodide package names and are passed unchanged to `pyodide.loadPackage`. The host serves the matching Pyodide files.

That is the route for **Python** code. 🔢 JavaScript-side code (an entry body, a
Node build step) that needs the same arithmetic without booting Pyodide uses
[numpy-ts](#-numpy-ts-numpys-api-as-one-module), NumPy's API as one ES module.

## Python entry point

The same stdlib-only Python helper works for a native browser ESM or the
generated module below. The asset is supplied by the caller; the helper
does not build, acquire or run it.

```python
from makimono import await_, entry_module, js

root = js.document.getElementById("chart")
traces = [{"type": "bar", "y": [3, 5, 8]}]
layout = {"title": {"text": "測定結果"}}

source = entry_module(
    {"./plotly.js": ("newPlot",)},
    await_(js.newPlot(root, traces, layout)),
)
```

Write this source as an `.mjs` file, or use PSWB's existing module_script()
for explicit HTML integration. Python generates native static imports from
the declared exports; the browser resolves them before executing the body.
There is no Node requirement for Python source generation
or the use of a browser-compatible module. Python variables and ordinary
lists/dictionaries compose the arguments; symbolic calls describe the work
that will run in the browser. No raw JavaScript strings or `consts` mapping
are needed for this example. A caller-authored body remains available for
event handlers, control flow and exports. This is not a
Python-to-JS interpreter or an arbitrary Node-API translator. Browser
compatibility and any additional Worker/WASM/assets remain provider contracts.

### Compose more than one module in the same entry

Declare local module specifiers and the required exports in one dictionary.
A list or tuple binds the original names; a nested dictionary maps export
names to local aliases (for example `{"default": "Plotly"}`). No handwritten
`await load()` or destructuring is needed. The browser eagerly loads only
the declared modules. This is native ESM, not tree-shaking of served files.
No registry, additional package, or per-library runtime wrapper is required.

```python
from makimono import await_, entry_module, js, new

source = entry_module(
    {"./exceljs.mjs": ("Workbook",),
     "./plotly.js": ("newPlot",)},
    await_(js.newPlot(js.root, [{"type": "bar", "y": js.values}], js.layout)),
    data={"sheet": "測定値", "values": [3, 5]},
    consts=dict(
        book=new(js.Workbook),
        sheet=js.book.addWorksheet(js.input.sheet),
        values=js.sheet.addRow(js.input.values).values.slice(1),
        root=js.document.getElementById("chart"),
        layout={"title": {"text": "測定値"}, "height": 280},
    ),
)
```

Static entries reserve `input` and `JSON`. Local bindings must be nonreserved
ASCII JavaScript identifiers; duplicates and invalid declarations are rejected
in Python. Export names and paths are escaped for module and inline HTML use.
Missing actual exports fail at native module link time. The optional
Chromium lane checks ExcelJS-to-Plotly data transfer with the declared static
imports and the identity of both delivered assets across two widths and themes.

For conditional or event-driven loading, pass a single specifier and call
`load()`, or use a name-to-specifier dictionary and call `load("sheet")`.
The lazy forms also reserve `load` and, for named entries, `modules`,
`Object` and `TypeError`.
An unknown or non-string name rejects before an import; explicitly named
`__proto__` is an ordinary key. The ExcelJS round-trip test verifies named
lazy import, alias identity and rejection of unknown names separately.
Async library operations still need their own `await` where applicable.

### Declare constants in Python

The optional `consts` dictionary emits native `const` declarations in insertion
order, after imports and JSON input and before the authored body. Plain Python
values (including strings) are serialized as JSON data, not executed. Use
symbolic expressions such as `new(js.Workbook)` or `js.document.getElementById("chart")`.
Expressions can refer to imported names, `js.input`, or previous declarations;
`await_(js.someAsyncFunction())` uses native top-level await. Later
declarations are not reordered or resolved automatically. A declaration
cannot reuse an imported or generated binding name. JSON follows JavaScript
numeric precision and rejects nonfinite numbers; `const` is not deep freezing.

The helper does not parse or evaluate JavaScript, and expressions and the
authored body must be trusted code. The expression wrapper rejects empty
expressions and inline script end/comment markup; this is not a sandbox or a
JavaScript syntax validator. Browser-dependent work still runs in the browser,
and the browser reports invalid expressions and forward references.
PSWB retains all HTML assembly. The existing optional browser lane uses
the declarations in Plotly/ExcelJS, fflate and 3Dmol rather than a second
code-generation path.

### Python-style symbolic calls

```python
from makimono import await_, entry_module, js

source = entry_module(
    {"./plotly.js": ("newPlot",)},
    await_(js.newPlot(
        js.document.getElementById("chart"),
        [{"type": "bar", "y": [3, 5, 8]}],
        {"title": {"text": "測定結果"}},
    )),
)
```

`js.name` refers to a browser binding; attributes, calls and indexing
compose native JavaScript expressions without evaluating them in Python.
Use `new(js.Workbook)` for constructors and `await_(...)` for native await.
Arguments may contain Python lists, tuples and string-keyed dictionaries
with nested symbolic expressions. Computed property keys preserve
`__proto__` as data. Strings remain data, not executable expressions.
A single expression or a list/tuple of expressions is an ordered entry body;
ordinary authored text remains available for control flow, exports and other
constructs. Use `JSExpr` only for explicitly trusted expressions that cannot
be written as symbolic calls (e.g. arrow functions). For a JavaScript property
that collides with a Python attribute such as `source`, use `expr["source"]`.
Python truth tests, comparisons, iteration and keyword arguments are not JavaScript
semantics and are rejected; references are resolved by the browser, not
Python. A Python variable assigned an expression does not create a JavaScript
binding: use `consts` when a result must be evaluated once and reused.
There is no transpiler, interpreter, AST inspection or per-library adapter.
The existing browser tests exercise the same entry with Plotly/ExcelJS,
fflate and 3Dmol; PSWB continues to handle HTML embedding.

## Build

Use Node 26 (the existing Tone build floor) and Python 3.12+.

```sh
npm ci --prefix tools/build/browser-modules --ignore-scripts
python -S tools/build/browser-modules/build.py tone /tmp/assets
```

Tone keeps the existing Synth/start/now/getContext contract and single
`tone-studio.min.js` ES module. 🎛 It also registers the studio voices (`VOICES`
in `build.py`): `voices` maps a name to its icon, the Tone instrument the module
exports (`Synth`, `Sampler`) and its options — 〰️ sine, 🔺 triangle,
🟥 square, 🪚 sawtooth and the sampled voices below. The receipt lists the same
`voices`, so a page can offer them before Tone loads; PSWB's player builds the
one a caller names and waits for `loaded()`.

🎼 A sampled voice plays real recordings (`SAMPLED` in `build.py`): one `.mp3`
per note from
[nbrosowsky/tonejs-instruments](https://github.com/nbrosowsky/tonejs-instruments)
at a fixed commit through js_adopt, every Git blob pinned (`Cs4.mp3` plays
C♯4 = D♭4; Tone's Sampler plays a recorded note as recorded and re-pitches the
nearest one for the rest). Its edits are CC-BY 3.0 (reviewed:
`license_reviewed`); its LICENSE and `sample-source-info.txt` travel with
every folder. Only instruments whose original recording's licence was
confirmed are registered:

| voice | original recording | its licence |
| --- | --- | --- |
| 🎸 guitar (one whole octave, C4–B4) | University of Iowa MIS | free for any use, no restrictions |
| 🪗 harmonium | Freesound 330410 by donyaquick | CC0 |
| 🎹 piano, ⛪ organ, 🎼 harp, 🎻 violin, contrabass, 🪈 flute, bassoon, 🎺 trumpet, 📯 french-horn, trombone, tuba, 🥁 xylophone | [VSCO 2 Community Edition](https://github.com/sgossner/VSCO-2-CE) (`4403009`) | CC0 1.0 |

Left out until their source is pinned down: bass-electric, guitar-electric and
saxophone ("Karoryfer", library not named), cello and guitar-nylon (Freesound
packs, CC BY 4.0 seen on one sound each, not on every file) and clarinet (no
source listed).

🥁 💿 The drum kit and the one-shot effects (`STAMPED` / `RECORDED` in
`build.py`) are Samplers too, of recordings two GitHub repositories ship under
a stated licence, at a fixed commit with every Git blob pinned; the statement
travels with its folder (`<folder>.LICENSE.txt`):

| voice | folder, source | its licence |
| --- | --- | --- |
| 🥁 drums (C2 kick, D2 snare, F♯2 closed hat, A♯2 open hat, C♯3 crash, A2 / B2 / D3 toms, G♯3 cowbell: the General MIDI keys), 💿 scratch, ⏪ backspin, 🐦 crow, 🔔 bell, 🚪 door, 💨 swoosh, 🫰 snap | `sonic-pi`: [sonic-pi-net/sonic-pi](https://github.com/sonic-pi-net/sonic-pi) `etc/samples` (`5aeee7a`), Freesound recordings its README links one by one | CC0 1.0 |
| 🐕 dog (`FX_Dog Barking.wav` by davidmenke), 🐓 rooster (`cockeril.wav` by Charliefarley) | `esc-10`: [karolpiczak/ESC-50](https://github.com/karolpiczak/ESC-50) (`33c8ce9`), the ESC-10 subset; both originals are CC0 on Freesound | CC BY 3.0 (reviewed) |

An effect plays its recording on C4 and the Sampler re-pitches it for every
other key, so a page stamps it like any note. Left out: ESC-50's classes
outside ESC-10 (cat, cow, frog … are CC BY-NC) and Sonic Pi's `misc_cineboom`
(its source page is gone).

`build.py tone OUT --adopt-tool ADOPT` delivers the module and every voice's
folder beside it (each voice's `baseUrl`, `./<folder>/`, is resolved against
the module); `build.py <folder> OUT --adopt-tool ADOPT` builds one. Without
`--adopt-tool`, `tone` builds the module alone.
PSWB's Successor studios and Portfolio's Pages workflows check out MAKIMONO's
`main` (🔁) for this build. PSWB's former
builder and npm lock are retired; its player and browser controls remain the
consumer boundary. Both consumers retain their real-audio browser checks.
The generated module, licenses and receipt are build outputs.

ExcelJS uses the parent `js_adopt.py` on `main` (🔁, as CI checks it out).
Set ADOPT to its actual checkout path. The builder stages the declared files in a temporary workspace using js_adopt; pass `--adopt-root DIR` only to rebuild from an existing verified workspace.

```sh
python -S tools/build/browser-modules/build.py exceljs /tmp/assets --adopt-tool "$ADOPT"
```

`exceljs.mjs` exports `Workbook` and the upstream default object. It is
bundled from the upstream browser distribution with esbuild, not from the
Node-specific dependency closure. It does not add an Excel implementation,
a formula evaluator, or a Python-specific wrapper. Browser callers can use
`const {Workbook} = await import("./exceljs.mjs")`. The workbook operations
belong to ExcelJS. Site-specific UI and file selection stay with PSWB/consumers.

### Plotly: `plotly.js`, the official full bundle (minified) as ESM

DRAgoWing's Python `static_svg` (DRAgoWing's own stdlib static SVG renderer)
serializes the native Plotly figure schema and draws its own stdlib SVG
subset. It is not Plotly.js. Keep that Python provider; serve the full
upstream Plotly.js 4.1.2 minified browser distribution as a single ES module
named `plotly.js` instead of adopting
another Python chart engine. `plotly.js` here is the official full Plotly.js
bundle, minified (公式の全部入りを圧縮したもの: upstream `dist/plotly.min.js`,
the same bytes as npm `plotly.js-dist-min@4.1.2`, all 47 trace types), not the
unminified upstream source. It is an ES module with a `.js` extension: browsers
load it by `<script type="module">`/`import` (GitHub Pages serves `.js` as
`text/javascript`), and Node loads it as ESM by syntax detection unless the
nearest `package.json` declares `"type": "commonjs"`. The full distribution is intentional: the existing
consumers also use Sankey, waterfall, heatmap and 3D traces, which a basic
partial bundle would not preserve.

Acquire the reviewed official release commit and license through the same
`js_adopt` provider, not a second fetcher:

```sh
python -S tools/build/browser-modules/build.py plotly /tmp/assets --adopt-tool "$ADOPT"
```

The builder checks the independently pinned original Git blobs as well as
the js-adopt receipt, then delegates ESM conversion/minification to the
existing pinned esbuild. It emits `plotly.js`, `plotly.LICENSE.txt`
and `plotly.build.json`. Python does not need Node to construct an entry:

```python
from makimono import await_, entry_module, js

figure = {"data": [{"type": "scatter", "x": [1, 2], "y": [3, 5]}],
          "layout": {"title": {"text": "測定値"}}}
source = entry_module(
    {"./plotly.js": ("newPlot",)},
    await_(js.newPlot(js.document.getElementById("chart"),
                      js.input.data, js.input.layout)),
    data=figure,
)
```

Pass a DRAgoWing figure's `to_dict()` in place of the dictionary when
available; PSWB's existing `module_script()` embeds the entry into HTML.
The module exports the full Plotly default object plus `newPlot`,
`react`, `purge` and `renderFigure(root, figure, options)`; the latter passes the figure data and caller-supplied layout/config overrides to `react`. It does not replace the upstream renderer or require Node at browser runtime. Some Plotly trace types require additional
assets or WebGL; the closed ESM check is not a universal offline guarantee.

Set `options.inheritTheme` to `true` to read the root element's current computed
color and font family on each render, use transparent paper/plot backgrounds,
and apply the shared `rgba(128,128,128,.3)` grid color. Every x, y and 3D
axis takes the inherited color for its line, ticks and zero line unless the
figure names that axis's `color`. A figure already drawn follows later theme
changes (attributes of `html` and `body`, or the device's color scheme)
without losing the reader's zoom. Figure font and axis
fields are merged with partial `options.layout` overrides; caller font family
and size take precedence over the inherited family, and the inherited color
is applied last. The supplied layout and options are not modified. This is
opt-in; dimensions, margins and other figure settings remain caller-owned.

Each output comes with its existing provider or adoption receipt, exact
SHA-256, raw and gzip sizes. CI builds all three twice, requires a closed ESM
with declared exports, and checks real ExcelJS workbook writeBuffer/load
using the emitted browser module in Node. In the same existing optional
build lane, real Chromium exercises the Plotly artifact with Python-authored
JSON, six supported trace types, react/purge, two widths and two themes;
its requests are intercepted with exact local artifact bytes. This is not
real audio acceptance or complete Plotly trace coverage. Existing PSWB/BTK
consumer acceptance and CCCC retention remain necessary.
The CI artifact is not a permanent asset store: reusable asset retention,
sync and restoration belong to CCCC and the existing locks. No new asset
registry or runtime npm installation is introduced.

### Optional WebGPU connection

WebGPU is a browser API, not a renderer MAKIMONO owns. The optional `webgpu`
recipe copies `webgpu.mjs` and this repository's MIT notice. It needs no npm
install and no GPU to build:

```sh
python -S tools/build/browser-modules/build.py webgpu /tmp/assets
```

`probeWebGPU()` returns `{available, software, vendor, architecture, description}`
or `{available: false, reason}`. A missing `navigator.gpu` or adapter is a normal
result: keep the existing WebGL, Canvas, or text path. Software adapters such as
SwiftShader count as available. `clearAndRead(width, height, color)` clears an
`rgba8unorm` target and reads the pixels back; it throws when no adapter is
present. Dimensions must be positive integers and at most 1,048,576 pixels.

The existing browser lane launches Chromium with SwiftShader and
`--enable-unsafe-webgpu` for this observation. The ordinary software WebGL
profile still leaves the adapter absent, so the missing-adapter path is checked
in the same lane. vgpu, Dawn and a Node WebGPU runtime are not added: they are
not the browser API, and MAKIMONO does not host a renderer or an MCP server.
Local model inference that already runs on CPU stays on the existing llama.cpp
path. Transformers.js keeps `device: 'wasm'` as the path that runs without an
adapter. The same pinned model can also run with `device: 'webgpu'` when a
software adapter is present; a missing adapter refuses that device and the
page keeps WASM.

### 🎨 Shiki: code colored at build time

Shiki highlights with VS Code's TextMate grammars and themes. It comes from the
same npm lock as Tone (`shiki` 4.6.1 and its dependencies; a consumer's
`npm ci` here now installs 52 more packages) and is bundled into one closed
`shiki.mjs` with the JavaScript regex engine, so there is no `.wasm`:

```sh
python -S tools/build/browser-modules/build.py shiki /tmp/assets
```

The module exports `codeToHtml(code, options)` and `languages`. The registered
grammars are `SHIKI_LANGUAGES` in `build.py` (Python, JavaScript, TypeScript,
JSON, shell, HTML, CSS, YAML, TOML, diff, SQL, Markdown, and their aliases such
as `py`, `js`, `bash`, `yml`); without `lang` the text is escaped and left
uncolored, and an unregistered grammar is an error rather than a guess.
The intended call is at build time, from Python through Node:

```python
from makimono import call_node

html = call_node("assets/shiki.mjs", "codeToHtml", [source_text, {"lang": "python"}])
```

The returned `<pre>` carries the colors of both themes (GitHub light and dark)
inline as CSS `light-dark()`, so the block follows the page's `color-scheme`
and the page ships **no highlighter JavaScript and no highlighter CSS**. The
same module also runs in a browser when a page must color text it only
receives at run time. Pass `themes`/`defaultColor` in `options` to override.
`shiki.LICENSE.txt` lists every bundled package; `shiki.build.json` records the
languages, themes, packages and the bundle's size and SHA-256.

The lane builds it twice (identical bytes), calls it from Python through Node
(Japanese text, `</script>`, an alias, plain text, an unknown grammar) and, in
Chromium, checks that the build-time HTML shows `#D73A49` under a light
scheme and `#F97583` under a dark one with nothing else loaded, and that the
browser and Node produce the same HTML. Where highlighted code is placed
(Markdown's `code_block` fence, a guide page) stays with markdown/PSWB.

## Native ESM: no Node build

[3Dmol.js 2.5.5](https://github.com/3dmol/3Dmol.js/releases/tag/2.5.5)
provides `build/3Dmol.es6-min.js`.
[fflate 0.8.3](https://github.com/101arrowz/fflate/blob/dcb3714a6c25db3a2748641019c5277413d09714/package.json)
provides `esm/browser.js`. Acquire with the existing js-adopt, then let the same
builder deliver them (no Node, no esbuild, no second recipe):

```sh
python -S tools/build/browser-modules/build.py 3dmol /tmp/assets --adopt-tool "$ADOPT"
python -S tools/build/browser-modules/build.py fflate /tmp/assets --adopt-tool "$ADOPT"
```
The builder pins the npm tarball integrity and the Git blobs of the module and
its license, runs `js_adopt check`, and writes `3dmol.mjs` byte for byte with
`3dmol.LICENSE.txt` and `3dmol.build.json` (bytes, gzip bytes, SHA-256).
Pass the delivered module to `makimono.entry_module`; 3Dmol is
544 KB (157 KB gzip), so a page that does not always show a molecule loads it
on demand with the single-specifier form and `load()`:

```python
from makimono import entry_module

source = entry_module("./vendor/3dmol.mjs", """
const {createViewer} = await load();
const viewer = createViewer(document.getElementById("molecule"), {backgroundColor: "white"});
viewer.addModel(input.pdb, "pdb");
viewer.setStyle({}, {stick: {}});
viewer.zoomTo();
viewer.render();
""", data={"pdb": pdb_text})
```

The Portfolio's ⚛️ molecule viewer (myon-bioinformatics.github.io) is the first
consumer: its Pages build calls this builder into `tools/vendor/`.
The existing Chromium test lane exercises both delivered modules through the
shared entry, at 320/1280 px and two themes. Python zipfile is the independent
ZIP interoperability witness; 3Dmol uses a two-atom synthetic PDB with expected
serials, elements, coordinates and rotation, plus a PNG receipt. Acquisition
uses Python -S with empty PATH, not Node. No actual scientific accuracy or GPU
performance claim follows from this synthetic test.

### WaveSurfer.js: opt-in waveform display

[WaveSurfer.js 8.1.2](https://github.com/katspaugh/wavesurfer.js/releases/tag/8.1.2)
(BSD-3-Clause) provides a browser waveform for a host-selected audio source.
It is not a replacement for Tone synthesis or SSIS audio analysis. It is not
loaded by default and is not wired into PSWB or Portfolio by this recipe.

```sh
python -S tools/build/browser-modules/build.py wavesurfer /tmp/assets --adopt-tool "$ADOPT"
```

The existing js_adopt path verifies the npm tarball and the builder verifies
the two member identities. The output is the upstream standalone ESM
`wavesurfer.mjs` (default export), its licence, and a build receipt, with no
Node build, plugins or additional requests. The existing Chromium lane
uses a synthetic WAV and verifies drawing and cleanup at both viewports
and in both themes. Host pages still own layout, audio selection and
accessible playback controls.

### More modules: 🧮 Temml, 🏹 Flechette, 🔢 numpy-ts, 🤗 Transformers.js, 🦆 DuckDB-Wasm

Four more official, closed ES modules are delivered the same way: the npm
tarball integrity and the Git blobs of the module and its license are pinned
in `build.py`, `js_adopt` acquires them with Python only, and the bytes are
written unchanged with a license and a receipt.

```sh
for name in temml flechette numpy-ts transformers; do
  python -S tools/build/browser-modules/build.py "$name" /tmp/assets --adopt-tool "$ADOPT"
done
```

| Module | Upstream (license) | Size (gzip) | What it connects |
| --- | --- | --- | --- |
| 🧮 `temml.mjs` | [Temml 0.14.0](https://github.com/ronkok/Temml) (MIT) | 479 KB (115 KB) | LaTeX → MathML text |
| 🏹 `flechette.mjs` | [Flechette 2.8.1](https://github.com/uwdata/flechette) (BSD-3-Clause) | 189 KB (44 KB) | Arrow IPC bytes ↔ tables |
| 🔢 `numpy-ts.mjs` | [numpy-ts 1.8.0](https://github.com/dupontcyborg/numpy-ts) (MIT) | 2.95 MB (680 KB) | NumPy's API in JavaScript |
| 🤗 `transformers.mjs` | [Transformers.js 4.3.2](https://github.com/huggingface/transformers.js) (Apache-2.0) | 588 KB (171 KB) | tokenizers, tensors, pipelines |

📜 `oss(*names)` in `build.py` lists, without building, the OSS each named module is made from (every module's when no
name is given): `{name, version, license, href}`, one row per GitHub repository (`name` its `owner/repo`, `href` its page; an
npm release, where it is developed), with 🎼 `tone`'s recordings. It is the list a page's 🚪 shows
(PySaiyanWeBoo's shared side); the page that delivers the modules names them.

A build step reaches a module's exports from Python by writing a small entry
beside it and calling that entry in Node. Nothing new is needed for this:
`entry_module` writes the entry and `call_node` calls it.

#### 🧮 Temml: MathML written at build time

Browsers draw MathML themselves, so a formula converted at build time needs no
math JavaScript on the page:

```python
from pathlib import Path
from makimono import call_node, entry_module

Path("assets/temml-bridge.mjs").write_text(entry_module(
    {"./temml.mjs": {"default": "temml"}},
    "export const mathml = (tex, options) => temml.renderToString(tex, options);"))
mathml = call_node("assets/temml-bridge.mjs", "mathml", [r"\frac{a}{b}", {"displayMode": True}])
```

`{"throwOnError": True}` turns a malformed formula into a failed build. Temml's
optional fonts and CSS are not delivered; the result uses the page's math font.
The lane checks that Node and Chromium return the same MathML text and that
Chromium lays the fraction out (numerator above denominator) at two widths and
two themes. Rich Markdown's `mathml` provider is unchanged (`ironlib.mathml`
has its own input syntax); accepting additional syntax there is the canonical Ironmate provider's decision.

#### 🏹 Flechette: a table as Arrow IPC bytes

`tableToIPC` / `tableFromIPC` carry typed columns (with nulls and Unicode)
across Node, Python, a Worker and the page as bytes instead of JSON. The lane
writes a table in Node (stream and file format), has Python check Arrow's
framing (the stream's continuation marker, the file's `ARROW1` magic at both
ends), reads it back in Chromium, re-encodes it there and reads that in Node
again. Bytes that are not Arrow are refused. No query engine is included.

#### 🔢 numpy-ts: NumPy's API as one module

`array`, `zeros`, `linspace`, `matmul`, `mean`, `sum`, `log`, `reshape`, `.T`,
`.tolist()` and the rest of the upstream export list, with no dependency and no
Pyodide boot. The lane draws its input values as A×10⁻ᴺ per run, computes in
Node and in Chromium, requires both to agree exactly, and compares them with
plain Python arithmetic (the independent witness); shapes that cannot be
multiplied are refused. Python code that needs real NumPy keeps using the
Pyodide room above. This is upstream's own NumPy compatibility, not a claim
checked here beyond those operations.

#### 🤗 Transformers.js and its engine

`transformers.mjs` is closed and its pure-JavaScript parts (tokenizers, `Tensor`)
work as delivered. Inference needs ONNX Runtime's engine, a separate folder
recipe: `ort-wasm-simd-threaded.asyncify.mjs` and its 27 MB `.wasm` from
`onnxruntime-web` 1.31.0-dev.20260914-8d85527a0, the exact version this
Transformers.js asks for.

```sh
python -S tools/build/browser-modules/build.py onnxruntime-web /tmp/assets --adopt-tool "$ADOPT"
```

Left alone, the module fetches the engine from jsDelivr at that version; a
page that serves the folder says where:

```js
env.backends.onnx.wasm.wasmPaths = new URL("./onnxruntime-web/", import.meta.url).href;
```

A page that serves its own model files turns the Hub off and names their
folder — as a **path**; a full URL there loads nothing:

```js
env.allowRemoteModels = false;
env.allowLocalModels = true;
env.localModelPath = new URL("./models/", location.href).pathname;   // models/<owner>/<name>/config.json …
```

The lane builds a tokenizer from a synthetic 8-token vocabulary (Python's own
lookup is the witness, Japanese and an unknown emoji included); checks that,
with a folder named and empty, the module asks for the engine only there; and
runs a real ONNX graph (a 2×2 float32 `MatMul`) in the delivered `.wasm` in
Chromium against plain Python.

It also runs **one pretrained model** end to end in Chromium:
[Xenova/all-MiniLM-L6-v2](https://huggingface.co/Xenova/all-MiniLM-L6-v2)
(sentence embeddings, 8-bit ONNX, 23 MB, Apache-2.0), pinned by Hub commit,
byte count and SHA-256 and fetched with `prepare_model_file`. Three questions
are each nearest (cosine, by more than 0.2) to the differently worded sentence
that answers them, the vectors have unit length, and all four WASM runs return
the same numbers. The same files also run with `device: 'webgpu'` on the
SwiftShader adapter, with the same nearest-sentence check and the same numbers
within that device. WASM and WebGPU vectors are not required to match each
other. Without an adapter, `device: 'webgpu'` fails to get a GPU adapter and
the WASM observation still runs. The WebGPU observation uses the same https
fixture as the other WebGPU checks, because the API is limited to a secure
context. No reference implementation checks the vectors themselves. The
engine folder stays the existing asyncify `.wasm`; this observation did not
need the separate jsep files.
The model is the test's own pin, not a builder recipe: models, their
acquisition and retention are the host's (and CCCC's) responsibility. The upstream bundle embeds ONNX Runtime Web's JavaScript (MIT);
its license arrives with the engine folder (`onnxruntime-web.LICENSE.txt`,
adopted from the release's commit because the npm tarball carries none).

#### 🦆 DuckDB-Wasm: SQL in a Worker, results as Arrow IPC

Two recipes, like Tone and its guitar: `duckdb` is the main-thread module,
`duckdb-eh` the engine folder (a Worker script and a 36 MB `.wasm`,
@duckdb/duckdb-wasm 1.33.1-dev57.0, DuckDB v1.5.4, MIT). Build both into the
same folder; `duckdb` also needs `npm ci` for esbuild.
The parent `js_adopt` tool (parent #586) receives MAKIMONO's locked CCCC
source for npm adoption. Within one adoption workspace, the three DuckDB
npm members share one integrity-keyed temporary `.ccz` tarball, while licenses
are still adopted separately. The remote integrity check stays independent.
The browser engine lane reuses a single workspace and records cache entry
counts, stored bytes and adoption timings in `engines/browser.json`.
Separate CLI calls with separate temporary workspaces do not share this cache;
no persistent cache or Worker state is introduced. The cache does not reduce
Wasm compilation time or prove lower peak memory use.

```sh
python -S tools/build/browser-modules/build.py duckdb /tmp/assets --adopt-tool "$ADOPT"
python -S tools/build/browser-modules/build.py duckdb-eh /tmp/assets --adopt-tool "$ADOPT"
```

`duckdb.mjs` (23 KB) exports `open(engine)` — it starts the Worker from the
`duckdb-eh/` folder beside the module, or from the folder URL given, and
returns upstream's `AsyncDuckDB` — and `queryIPC(connection, sql)`, one
statement's result as Arrow IPC bytes. 🏹 Flechette reads them:

```python
from makimono import await_, entry_module, js

source = entry_module(
    {"./duckdb.mjs": ("open", "queryIPC"), "./flechette.mjs": ("tableFromIPC",)},
    js.console.table(js.rows),
    data={"sql": "SELECT 42 AS answer"},
    consts=dict(
        database=await_(js.open()),
        connection=await_(js.database.connect()),
        rows=js.tableFromIPC(await_(js.queryIPC(js.connection, js.input.sql))).toArray(),
    ),
)
```

Upstream's module imports Arrow JS only to wrap results. That import is closed
with a stub, so **`connection.query()`, `send()` and `insertArrowTable()` are
not available** and say so (`Arrow JS is not part of duckdb.mjs …`); everything
that does not touch Arrow JS (`connect`, `registerFileText`, `queryIPC`, …) is
upstream's own. The Worker script must be same-origin with the page. `open`
rejects when the engine cannot start instead of waiting forever.

The lane runs one aggregate over Japanese column names, a `NULL` and per-run
A×10⁻ᴺ values in Chromium and compares it with SQLite (stdlib) running the
same statement; a syntax error, the Arrow JS path and a missing engine folder
are each refused with a message. The 64 MB of engine files are built into a
temporary folder there; only `engines/browser.json` is kept as evidence.
Memory is bounded by WebAssembly (4 GB, browsers often less).

SSIS owns scientific input/geometry/force-field validation. DRAgoWing owns
general figure contracts and measurement visualization. 3Dmol owns molecular
representations, surfaces and rendering. Temml owns LaTeX parsing, Flechette the Arrow
format, numpy-ts its numerics, Transformers.js and ONNX Runtime tokenization
and inference, DuckDB its SQL engine, Shiki grammars and themes. MAKIMONO only connects the existing
assets; no new renderer, compression algorithm, runtime or registry.

## Mermaid: optional closed browser module

The official Mermaid 12.4.1 browser distribution is optional and uses the same
`js_adopt`/CCCC acquisition and existing esbuild snapshot as the other modules.
No npm dependency is added to MAKIMONO's default package or the builder lock.
The tarball integrity agrees in [nlohmann/json's pinned lock](https://github.com/nlohmann/json/blob/f34c246038fae9e95b944246c01d9e7c0444cfe3/docs/mkdocs/scripts/mermaid/package-lock.json)
and [github/gh-aw's pinned lock](https://github.com/github/gh-aw/blob/99dfcb3b9f68e3094d7e85fff9ead6b6e6e1ba20/docs/package-lock.json).
The [upstream IIFE build](https://github.com/mermaid-js/mermaid/blob/9667c1be1b0735890aa3d2663b4bc3a9cd5be613/.esbuild/util.ts)
explicitly disables splitting; the exact global-export footer is replaced with
an ESM default export. A changed footer fails the build. The source license and
THIRD_PARTY_NOTICES are retained in the output license.

```sh
python -S tools/build/browser-modules/build.py mermaid /tmp/assets --adopt-tool /path/to/js_adopt.py
```

Output: `mermaid.min.mjs`, `mermaid.LICENSE.txt`, `mermaid.build.json`.
The receipt records byte/gzip sizes and SHA-256. The actual API requires a DOM;
this is not a Node-only render or a new graph engine. Import only when needed.
The default export disables automatic document scanning and starts with strict
security and SVG labels. Host code must keep untrusted Markdown in an isolated
rendering document, disallow untrusted config overrides, preserve CSP, and
embed the result as an inert image rather than inserting raw SVG into the host.
The existing Chromium lane tests trusted static fixtures in two themes and at
320/1280px, actual label content, invalid syntax and absence of global exports.
No public page or extra workflow is added.


## Pixel art in the browser

Build either module independently with the [shared builder](#build). Set
`ADOPT` to the path of the parent checkout's `tools/js_adopt.py`.
Each command emits one ESM, a `.LICENSE.txt` and a `.build.json` receipt.
Importing either module makes no requests and starts no process.

```sh
npm ci --prefix tools/build/browser-modules --ignore-scripts
python -S tools/build/browser-modules/build.py aseprite /tmp/assets --adopt-tool "$ADOPT"
python -S tools/build/browser-modules/build.py pixelsprite /tmp/assets --adopt-tool "$ADOPT"
```

### Draw dots or a sprite-sheet frame

`aseprite.mjs` connects the eight [palette presets](https://github.com/asugan/aseprite-mcp-rust/blob/03f9e7403713cfe4226aa4cdc88c1ebceb277964/src/presets.json)
and the flat [draw_rows convention](https://github.com/asugan/aseprite-mcp-rust/blob/03f9e7403713cfe4226aa4cdc88c1ebceb277964/src/drawing.rs)
from asugan/aseprite-mcp-rust v0.1.0 (MIT) to Canvas 2D. Only the palette
data and license come from the release. MAKIMONO supplies the two Canvas
calls below. No editor, Rust binary, Lua runtime or MCP client is needed.

```js
import {presets, drawRows, drawFrame} from "./aseprite.mjs";

const ctx = document.querySelector("canvas").getContext("2d");
drawRows(ctx, {
    x: 1, y: 1, rows: [".aa.aa.", "aaaaaaa", ".aaaaa.", "..aaa..", "...a..."],
    legend: {a: presets.pico8[8]},
});
// With an already decoded PNG and its Aseprite JSON export:
// drawFrame(ctx, sheet, metadata.frames[0], 12, 0, 2);
```

Each Unicode code point occupies one cell. Rows must have equal widths and
at most one million cells in total. Unmapped characters leave pixels alone.
Use `#00000000` to erase. A legend accepts RGB or RGBA hex in short or long
form. Input errors are checked before painting. `drawFrame` accepts one
frame record from an array or keyed export. It honours trimmed offsets,
uses integer nearest-neighbour scaling and rejects rotation or rectangles
outside the sheet. The host selects the frame, position and timing.
Layer editing, outlines and reading binary `.aseprite` files are outside
this flat drawing interface.

### Generate or colour a silhouette

`pixelsprite.mjs` re-exports the [browser sampler and caption encoder](https://github.com/umanets/pixelsprite/tree/9be92c73597f53d85d7f6f5019266c4f0d14bd50/docs/demo).
The Apache-2.0 code ships with its NOTICE. The separate
[model weights](https://huggingface.co/ihor-umanets/pixelsprite-canvas-v2/tree/0a29494e9fc020a26feb6f97ec2047fc207ce898)
are **CC BY-NC 4.0**. No weights, runtime, tokenizer or demo page are
bundled. Supply ONNX Runtime Web, verified asset locations and a byte
reader when choosing inference. For typed captions, the upstream demo
uses `@huggingface/tokenizers` with the encoder identified by `ENCODER`.

```js
import {loadModel, modelFiles, loadTextEncoder, encoderFiles} from "./pixelsprite.mjs";

const model = await loadModel({ort, files: modelFiles(modelBase), fetchBytes});
const encoder = await loadTextEncoder({ort, Tokenizer, files: encoderFiles(encoderBase), fetchBytes});
const vector = await encoder.encode("blue mushroom");
const {images, size} = await model.generate({vector, n: 1, size: 16, seed: 0});
ctx.putImageData(new ImageData(model.rgba(images[0]), size, size), 0, 0);
```

Sizes are 16, 24 and 32 px. To colour an existing silhouette, pass a
`Uint8Array(size * size)` as `mask`, with zero outside the shape.
The upstream index `-1` is transparent, while index `0` is a colour.
For PSWB's indexed grid reserve transparent entry zero and shift indices
by one. The browser tests compare RGBA bytes with PSWB at two widths and
two themes, using fixed indices and local PNG data without model downloads.

## FormFrame jobs from JavaScript

Build `formframe` to prepare jobs in a browser, Worker or Node. The builder
reads the [FormFrame input schema](https://github.com/sungkue/FormFrame/blob/79a8b1108d0880d8cb296d3855a23aa9a25502d5/job.schema.json)
at a fixed commit. It extracts the top-level fields of all 42 operations.
FormFrame handles model creation, rendering and full validation locally.

Set `ADOPT` to the parent checkout's `tools/js_adopt.py`. The existing
[build tools](#build) produce one self-contained module, its license and
a receipt with the source identities, SHA-256 and raw and gzip sizes.

```sh
npm ci --prefix tools/build/browser-modules --ignore-scripts
python -S tools/build/browser-modules/build.py formframe /tmp/formframe --adopt-tool "$ADOPT"
```

For a model and a still, save these strings as UTF-8 files in the same
directory. Relative paths are resolved from the job file.

```js
import {operations, jobJSON} from "./formframe.mjs";

const model = jobJSON("make-model", {
    output: "cube.glb", script: "cube = box(1, 1, 1)"
});
const still = jobJSON("shot", {
    model: "cube.glb", output: "still.png", frame: 0, width: 96, height: 96
});
```

`operations.shot.fields` lists accepted keys and `operations.inspect.required`
lists the unconditional requirements for inspection. Both exclude `op`,
which `jobJSON` supplies. Pass plain JSON data. Unknown operations, unexpected
top-level keys, missing unconditional fields, nonfinite numbers and unsafe
integers raise errors. FormFrame checks field types, conditional requirements,
nested parameters, paths and resources. Use a trusted job and fresh outputs
with the [matching CLI](https://github.com/sungkue/FormFrame/blob/79a8b1108d0880d8cb296d3855a23aa9a25502d5/docs/GUIDE.md#run-a-job).

```sh
formframe submit --dry-run --json model.json
formframe submit --json model.json
formframe submit --dry-run --json still.json
formframe submit --json still.json
```

For a PNG sequence, omit `frame`, set `format` to `"png_seq"`, choose a
directory for `output` and set an inclusive `start_frame` and `end_frame`.
Importing the ESM starts no process and makes no network request. The host
chooses when to save and submit a job. No Rust binary, FFmpeg or player is
bundled. The optional browser test records only observations in CI.

The recipe retains the upstream [AGPL-3.0-or-later license](https://github.com/sungkue/FormFrame/blob/79a8b1108d0880d8cb296d3855a23aa9a25502d5/LICENSE)
in `formframe.LICENSE.txt`. Keep this build opt-in and review the
[provider's terms](https://github.com/sungkue/FormFrame/blob/79a8b1108d0880d8cb296d3855a23aa9a25502d5/LICENSE-COMMERCIAL.md)
before distributing generated assets or offering a hosted service.

## Optional sketch, 3D and motion modules

The following registrations are independent choices, not default Python/HTML
loads. They reuse the pinned js_adopt source/receipt path and existing esbuild
only when necessary. Use `build.py NAME OUT --adopt-tool "$ADOPT"`; run
the existing locked build setup (`npm ci --prefix tools/build/browser-modules
--ignore-scripts`) for three, roughjs, motion and cvat-canvas. Each module emits its
own license and build receipt. The existing browser fixture composes the
seven modules locally at 320/1280 px in both themes and rejects network
requests. The actual browser/build results are required before publication.

| Name | Upstream | Scope |
| --- | --- | --- |
| three | [Three.js r188](https://github.com/mrdoob/three.js/tree/ef8cc6431ec0caea30aa9326dcf5d55d83f77391) | Full WebGL module plus its core, one closed ESM; not add-ons |
| three-webgpu | Same Three.js r188 pin | `three-webgpu.mjs` from `three.webgpu.js`, `three.core.js`, `three.tsl.js` and `three.nodes.js`; `WebGPURenderer` uses a software adapter when present and falls back to WebGL2 when none is |
| cvat-canvas | [CVAT v2.87.0](https://github.com/cvat-ai/cvat/tree/10e1daac168dc7afe073000a743c4de7ce596e62/cvat-canvas) `cvat-canvas` | One closed ESM of the 2D annotation canvas. The host supplies the frame bitmap and object states. CVAT UI, `cvat-core` server client, and `cvat-canvas3d` are not included |
| anime | [Anime.js v5.0.0](https://github.com/juliangarnier/anime/tree/7335a6585502055b8ee85272822d9dafac0f4310) | Native ESM, no React |
| lottie | [Lottie-web](https://github.com/airbnb/lottie-web/tree/bede03d25d232826e0c9dca1733d542d8a7754fb) | Native SVG light player, not the expression-enabled/full player; trusted local animation data only |
| roughjs | [Rough.js 4.6.6](https://www.npmjs.com/package/roughjs/v/4.6.6) | Official closed browser ESM distribution, default export |
| motion | [Motion 12.40.0](https://www.npmjs.com/package/motion/v/12.40.0) | Official vanilla browser distribution; named animate/scroll/inView/stagger and upstream default object, not React |
| paperkit-2d | [Papercraft](https://github.com/xikhar/papercraft/tree/30e9aaff8aa244e2237f3ea8921952dcd2e8cda8) | Native deterministic Canvas 2D paper primitives |
| paper-motion | [Papercraft](https://github.com/xikhar/papercraft/tree/30e9aaff8aa244e2237f3ea8921952dcd2e8cda8) | Native engine-free paper motion primitives |

`cvat-canvas.mjs` is CVAT's own 2D canvas from tag v2.87.0, bundled with the
versions that release locks: svg.js 2.7.1 and its draw, drag, resize and select
plugins, Fabric 5.3.0, lodash 4.18.1, lru-cache 11.2.7, polylabel 1.1.0 and
martinez-polygon-clipping 0.8.1. The build compiles the pinned `canvas.scss`
and injects that CSS when a document exists. A page constructs `Canvas`,
appends `html()`, and calls `setup` with a frame whose `data()` resolves to
`{renderWidth, renderHeight, imageData}` and with object states. The browser
lane draws one rectangle on a 32×24 px frame and checks the box
`[4, 3, 16, 12]`. The same box is then cut out of the frame bitmap with
`createImageBitmap`, and the cropped pixel is the blue rectangle. Label Studio, labelme, the CVAT server and the 3D canvas
are separate applications or clients and are not part of this recipe.

The exact npm archive integrities for Rough.js and Motion are taken from
[Open Design's pinned pnpm lock](https://github.com/nexu-io/open-design/blob/b7b1fc18b5e15c70f8fc50b183a04c4325bcea8b/pnpm-lock.yaml);
js_adopt verifies them during actual acquisition. The Git inputs have exact
commit and blob identities. No generated bundles are committed. Preserve
upstream license statements and bundled third-party notices; review bundled
dependency notices before downstream publication.

## Lightweight media studios (optional ESMs)

Prefer the browser's existing APIs (Canvas, Web Audio, MediaRecorder,
WebCodecs, Blob) when they meet the requested output. The following are
individual, on-demand recipes, not a combined studio runtime. They do not
require a Python package, Node at runtime, an inference model or a separately
installed codec. Native browser codec availability still varies; test the
required codec on the actual browser and secure context before enabling export.

| Recipe | Pinned source | Output and scope |
| --- | --- | --- |
| `mediabunny` | [Mediabunny 1.65.2](https://github.com/Vanilagy/mediabunny/tree/v1.65.2), MPL-2.0 | `mediabunny.mjs`, unchanged upstream ESM; container/audio/video I/O, browser codecs and PCM, no optional codec extensions |
| `jimp` | [Jimp 2.3.1](https://github.com/jimp-dev/jimp), npm, MIT | `jimp.mjs`, unchanged official browser ESM; read PNG/JPEG/GIF/BMP, crop, resize, and write PNG or JPEG. Fonts stay a separate `jimp/fonts` import and are not part of this recipe |
| `tone-midi` | [Tonejs/Midi](https://github.com/Tonejs/Midi), npm 2.0.28, MIT | `tone-midi.mjs`, `Midi` for Standard MIDI file read/write; no synthesizer |
| `osmd` | [OpenSheetMusicDisplay 2.3.1](https://github.com/opensheetmusicdisplay/opensheetmusicdisplay/tree/2.3.1), BSD-3-Clause | `osmd.mjs`, `OpenSheetMusicDisplay` for MusicXML notation as SVG; load only when needed |
| `gifenc` | [gifenc 1.0.3](https://github.com/mattdesl/gifenc/tree/15e2c3e65ed03c977b42fec48de59b05ee9b9f54), MIT | `gifenc.mjs`, unchanged upstream ESM, palette quantization and GIF frame encoding from Canvas pixels |
| `crunch-glass` | [crunch-code `web/js/ultimate/glass-sound.js`](https://github.com/balaena01/crunch-code/blob/ace2f05c45c03162a3ccb73d67b9f8a412a8be68/web/js/ultimate/glass-sound.js), MIT | `crunch-glass.mjs`, unchanged upstream ESM; `prepareGlass`/`breakGlass` pre-render a procedural stereo glass break (no samples) and play it through a caller's Sfx-shaped voice budget/router |

Adopt with the existing js_adopt tool and its CCCC cache; npm releases
have exact tarball pins in the recipe, Git files have pinned blob SHAs.
The two UMD distributions are wrapped by the existing pinned esbuild, not
loaded with a script tag or resolved with an additional npm install.

```sh
# Use an existing canonical QueRyu js_adopt checkout.
# Native ESMs need no npm ci. For tone-midi and osmd only:
npm ci --prefix tools/build/browser-modules --ignore-scripts
for name in mediabunny jimp tone-midi osmd gifenc crunch-glass; do
  python -S tools/build/browser-modules/build.py "$name" /tmp/assets --plan
  python -S tools/build/browser-modules/build.py "$name" /tmp/assets --adopt-tool "$JS_ADOPT"
  python -S tools/build/browser-modules/build.py "$name" /tmp/assets --plan --max-bytes 2000000 --max-joules 10
done
```

The byte/J limits above are example budgets, not defaults. The emitted
`*.build.json` supplies delivered raw/gzip bytes and SHA-256, not the
cold npm archive transfer or RAM/VRAM. An energy estimate without a
hardware and workload basis stays null. The existing Chromium lane
records cold per-page module imports and small local operations: MIDI
round trip, a 4×3 px Jimp crop plus PNG and JPEG bytes, MusicXML/SVG, two GIF frames with browser-decoded pixels and
delays, an offline-rendered glass break (no AudioContext or gesture), PCM WAV and (when available) VP8 WebM. The cost receipts and
`media.browser.json` use that lane; network acquisition, memory, physical
joules and the RTX 2070 SUPER/M1 devices remain unmeasured. A codec not
available is recorded as such, not a passed encode. Do not extrapolate a
tiny fixture to long/HD video. For scale, one 1920×1080 px RGBA frame
is 8,294,400 bytes before encoding; do not retain every frame at once.

The canonical production roles stay separate:

- PSWB composes existing studio UI, previews, input/output and lazy calls
  (no new page). [SSIS note-plan calculations](https://github.com/myon-bioinformatics/SciSeqInfSuites/blob/d3ea3b8b31e291b16fbfb7d41443926fa25e106c/ssislib/signal.py)
  and the existing Tone playback remain the music computation and sound.
- [Ironmate MusicXML](https://github.com/myon-bioinformatics/Ironmate/blob/6beac7b30aa6f20ca0962ddbf903d5cf2aec04a5/ironlib/music_xml.py)
  owns score serialization; OSMD supplies only browser notation rendering.
- [DRAgoWing GIF](https://github.com/myon-bioinformatics/DRAgoWing/blob/bf94e12d67bb5c53d21285b0cee531e462d0f2f0/dragolib/gif.py)
  retains the existing Python renderer; gifenc serves the browser-only
  Canvas-to-GIF path. Use native Canvas for static images and existing
  animation modules for frames. Jimp is the browser image editor for
  crop, resize and JPEG, which the Python PNG/APNG stand-in does not cover.
  Mediabunny provides file packaging, not
  a new timeline, rendering engine or playback UI.
- [PSWB sfx.js](https://github.com/myon-bioinformatics/PySaiyanWeBoo/blob/28a1ebc41b9bfec69dd3ff90fcbcd2d7e67cf69d/pswlib/sfx.py)
  owns the crunch-code `Sfx` core (gesture-started WebAudio, idle nap, voice
  budget, reverb, tone/noise/clink, `dispose`) and the opt-in Play/Stop
  controls. Upstream `web/js/audio.js` imports the game's swarm and music
  couplings, so it is no standalone ESM and has no recipe here. Only
  `glass-sound.js` stands alone. The rest of crunch-code (agent harness,
  game UI, game-specific sounds, music player, `SlotSfx`/`SwarmSfx`/`BossSfx`)
  is not adopted. At the pinned commit the selected audio is code-generated
  (no recorded samples). Its MIT notice (Copyright (c) 2026 balaena01) is
  the only license that applies to it. Unmeasured: real-gesture AudioContext
  start, stop and release, duplicate initialization (PSWB Node lifecycle
  check only, BTK browser evidence pending), RAM and joules.

CI retains only media observation and build receipts, not the provider
binaries. For local use the builder emits the upstream license beside each
module. Before downstream redistribution, review bundled dependency notices
(e.g. MIDI and OSMD dependencies) and preserve the applicable source access
and license notices, including Mediabunny's MPL-covered source. A recipe
registration or successful browser case is not redistribution clearance.

## 🌾 Text to speech: kome-tts, and 🫘 mame-tts for pronunciations

[kome-tts](https://github.com/satoru-net/kome-tts/tree/a8caeb48177f0e72d567442a244254446580785a) reads Japanese text aloud
with one synthetic voice (`mio`), without network or GPU. Its main program takes the readings of kanji from macOS, iOS or
Windows; the recipe takes its [`standalone/`](https://github.com/satoru-net/kome-tts/tree/a8caeb48177f0e72d567442a244254446580785a/standalone)
edition, which carries its own readings and runs wherever JavaScript and WebAssembly SIMD do. `kome-tts/` is a folder of
unchanged upstream files, pinned by commit and Git blob; no `npm ci` is needed.

```sh
python -S tools/build/browser-modules/build.py kome-tts /tmp/assets --adopt-tool "$JS_ADOPT"
```

```python
from makimono import japanese_speech_wav, save_japanese_speech

wav = japanese_speech_wav("今日のお米は、とてもおいしい。", "/tmp/assets/kome-tts")          # bytes of a WAV file
save_japanese_speech("東雲さんです。", "/tmp/assets/kome-tts", "out.wav",
                     voice="full", reading="シノノメサンデ'ス")      # → {"path", "bytes", "seconds", "readings"}
```

| | |
| --- | --- |
| 🔊 Output | WAV, 24 kHz, 16-bit, mono; the same text gives the same bytes |
| 🎚 `voice` | `"min"` 15.8 KB (default), `"30k"` 30.4 KB, `"full"` 58.9 KB: one voice, three sizes |
| ⏩ `speed` | 0.25 to 4 |
| 🈁 Ruby | the manuscript's own readings, see below |
| ✏️ `reading` | the whole text in katakana, `'` where the pitch falls, `/` between phrases, `_` for a pause: corrects a misread name |
| 📦 Folder | 878 KB: engine 468 KB, readings 213 KB, English words 54 KB, three voices 105 KB, JavaScript 23 KB, notices 14 KB |
| ⚠️ `ValueError` | nothing to read (only symbols or emoji), a sentence in another script, or a sentence over 1,000 sounds |

**🈁 A misread word, a pronounced word.** The text is Markdown, and its ruby is what the voice says: `{辛|から}い` where the word
stands, or once for the whole manuscript in a TOON table. The page draws the same table (`markdown_to_html(ruby=markdown_readings(…))`),
so a reading is written once for the eye and the ear. A reading between slashes is a pronunciation (IPA):

````python
save_japanese_speech("""
```toon
readings[2]{text,reading}:
  辛い,からい
  Python,/ˈpaɪθən/
```
辛い料理を食べて、Python を学ぶ。
""", "/tmp/assets/mame-tts", "out.wav")
````

| Folder | A pronunciation becomes | English words a recognizer picked out |
| --- | --- | --- |
| `kome-tts` | the nearest katakana (パイサン): it has Japanese sounds only | 5 of 30, 6 of 16 in pairs such as red / read |
| `mame-tts` | English sounds, in the same breath as the Japanese around them | 24 of 30, 13 of 16 in pairs |

[mame-tts](https://github.com/shunmoridev/mame-tts/tree/f44c29d238e4d8ee122990a276c34e3d9fbbbfb8) is the project kome-tts grew from:
the voices `mio` (default; kome-tts's voice, from a larger model), `yamato`, `heart` and `michael` (the last two learned from English
only), 655 KB, `build.py mame-tts`, the same call. The recognizer is PocketSphinx 5 given the 30 words (or the two of a pair) to choose
from, each word spoken alone; it is old and no judge of naturalness. A sound English does not have becomes a near one (French /ʁ/ →
R), and a sign no sound is known for is refused. Where the engine already reads a word as its ruby says, the word keeps the pitch
the engine knows for it.

From Node, `py_launch.cjs` calls the same function: `call("makimono.py", "save_japanese_speech", [text, folder, "out.wav"])`.

**🔊 On a page**, `voice_module()` is the same code as one ES module: serve its text beside the two folders, import it and call
`speak(paragraphs, {skip: true})`, which gives `{wav, seconds, readings, skipped}` or `{refused}`. A paragraph is a list of
`[words, reading or null]`, which the page's own `<ruby>` already holds. Nothing is fetched before the first call: kome-tts then,
and mame-tts (the same voice) only for a paragraph with a pronunciation. `skip` leaves out a sentence that cannot be read. An engine
that did not load rejects, and is tried again on the next call.

```python
from makimono import voice_module
Path("site/voice.mjs").write_text(voice_module(kome="./kome-tts/", mame="./mame-tts/"), encoding="utf-8")
```

For a selector, `makimono.speech_voice_catalogue()` and the generated module's `voiceCatalogue()` expose the same four stable
`mame:<voice>` ids, engine options, language scope, WAV capability, notice filename, a `credit` line and the pinned
`source_url` without loading an engine, so a consumer can carry attribution into finished-work metadata or a manuscript
from the catalogue instead of restating provider terms. Mio is listed
once: Kome's compressed `min`/`30k`/`full` variants are the same speaker, not other voices. Heart and Michael are trained in English only;
a selector should not promise their Japanese reading quality. These voices are speech/WAV, not score-driven singing or pitch control.
`voiceCatalogue()` returns an independent copy. Unknown engine, voice, or out-of-range speed is refused before fetching any model.

A page can also import `./kome-tts/index.js` itself (`load`, `wav`); the lane requires Chromium's WAV to equal Node's byte for byte.
One call starts one Node process: on a 4-core 2.6 GHz x86-64 Linux container with Node 26.15.1, 2.7 s of speech took 0.27 s and
127 s took 2.9 s (median of 7 calls). Emoji are skipped, `①②③` is read as 123, and names and homographs can be misread; upstream
reports 79.6% of the JSUT sentences read without a mistake. Nobody has judged the sound here.

**License and voice.** Both are Apache-2.0 and share the origin below; mame-tts adds CMUdict's notice and learned `heart` and
`michael` from Kokoro-82M (Apache-2.0). kome-tts: code and weights are Apache-2.0; `kome-tts.LICENSE.txt` holds the license, upstream's NOTICE and the
IPA dictionary's notice, and must travel with the folder. It is an unofficial derivative of chibi-tts and mame-tts. The voice was
distilled from chibi-tts, whose training speech was generated by
[Irodori-TTS v4.1-Small](https://huggingface.co/Aratako/Irodori-TTS-v4.1-Small) (MIT) from a text description, not recorded from
a person. That model's card adds ethical restrictions (no impersonation without consent, no deepfakes or misinformation),
which kome-tts repeats as a request, not a license term, and does not disclose its own training recordings; upstream leaves
commercial use to the user's judgement for that reason. `kome.wasm` also contains Rust crates (`lzma-rs`, MIT, among others)
that upstream's NOTICE does not list: review them before redistributing the folder.

Not adopted: `web/lamejs` (MP3, LGPL-3.0), `native/` (sanoTTS-jp and Piper Plus voices with their own terms), the
macOS/iOS/Windows programs, the training code and `cli.js`.

## Procedural PBR materials (external provider)

[MapSynth (formerly Matsynth)](https://github.com/xirtus/Mapsynth) is an optional native Rust
provider for procedural surfaces, not a required MAKIMONO dependency,
browser ESM, model, or another renderer. Reviewed revision:
[`43de6b6f`](https://github.com/xirtus/Mapsynth/tree/43de6b6ff9ce85756360b4a750c2d28e41ec39f0).
The [manifest](https://github.com/xirtus/Mapsynth/blob/43de6b6ff9ce85756360b4a750c2d28e41ec39f0/Cargo.toml)
specifies Rust 1.95+, edition 2024, the `image` crate, and an opt-in GPU
feature; the basic CPU generator needs no GPU. The
[license](https://github.com/xirtus/Mapsynth/blob/43de6b6ff9ce85756360b4a750c2d28e41ec39f0/LICENSE)
is MPL-2.0. Preserve notices and the applicable source offer/access for
covered software and review dependency notices before redistribution. No
source, binaries, reference scans or generated assets are bundled here.
The same repository was renamed; the historical `matsynth` plan and verified
pin stay unchanged. The newer [reference revision](https://github.com/xirtus/Mapsynth/tree/8b407c5f54c63415d3c180255ff3d35b8b10f9b9)
renames the crate/CLI and retains MPL-2.0. Its metadata and material source
identity are recorded separately; no newer GPU path or runtime is adopted.

Use the pinned provider's
[native CLI](https://github.com/xirtus/Mapsynth/blob/43de6b6ff9ce85756360b4a750c2d28e41ec39f0/src/bin/matsynth.rs)
or original Rust library from a separately managed checkout:

```sh
# From the pinned Matsynth checkout, provision Rust and locked dependencies separately.
cargo run --locked --release -- gen --mats bark --size 256 --seed 7 --out /tmp/matsynth-256-a
cargo run --locked --release -- gen --mats bark --size 256 --seed 7 --out /tmp/matsynth-256-b
cargo run --locked --release -- gen --mats bark --size 1024 --seed 7 --out /tmp/matsynth-1024
```

The original `grow(name, n, seed)` / `Material::write` emits four maps
per material. The [map implementation](https://github.com/xirtus/Mapsynth/blob/43de6b6ff9ce85756360b4a750c2d28e41ec39f0/src/material.rs)
defines their distinct meanings:

| Map suffix | Encoding / meaning |
| --- | --- |
| `_diff` | RGB8 sRGB albedo (linear-light source converted to sRGB) |
| `_nor_gl` | RGB8 encoded tangent-space normal, OpenGL +Y convention |
| `_rough` | Grayscale8 perceptual roughness, linear numeric data |
| `_disp` | Grayscale16 normalized height, not absolute metres |

Surface growth, deposited material, fractures and weathering produce
seeded material variation. The native generator can rebake at a new
resolution, unlike enlarging a fixed photo. A baked PNG still has finite
resolution and cost rises with size; do not promise unlimited sharpness
or resolution-invariant geometry. The provider also has a coordinate-based
solid-material function `solid::look` and `SOLID_WGSL` (a shader source,
not an ES module), plus an experimental object-space UV bake
(`matsynth_object`). These are separate routes, not proof of a working
browser shader or a mesh renderer. Some tone/shape presets are fitted to
reference scans; the separate tracing route explicitly requires a scan.
Only the `gen` path above is proposed for a first no-photo handoff.

For a future 3D/material consumer, keep a bounded typed material/seed/size
selection (validate before invocation; the CLI falls back to defaults for
some malformed numeric arguments). Let Matsynth own generation, existing
DRAW PNG support check maps, QueRyu/gh_identity identify sources, CCCC
retain verified bytes, and PSWB supply controls. Compare maps first on
MAKIMONO's existing Three.js browser test surface with the correct color
spaces and normal convention. Portfolio's current 3D workshop is a Plotly
mesh3d editor, not a Three.js PBR material consumer. Preserve its existing
JSON/TOON save and reopen contract; do not switch its renderer for this
registration. The 16-bit displacement map needs a separately known scale;
do not infer metres or substitute it for mesh geometry. An existing
gallery or image-workshop material preview is another candidate consumer.
No automatic acquisition from an open page.

Aoi should first compare 256 px and 1024 px outputs, same-seed repeated
runs, different seeds, all four PNG dimensions/bit depths, map validity,
same-UV close crops, 2×2 tile seams, color-space/normal convention and
missing/corrupt-map rejection.
Record source revision, Cargo.lock identity, toolchain, parameters,
hashes, elapsed time and peak RAM; use BTK on the actual selected 3D
workshop renderer for near/far display and texture disposal. An isolated native CPU witness in [Aoi #624](https://github.com/myon-bioinformatics/Aoi/pull/624)
built the pinned Rust 1.95.0 source and verified all four same-seed
256² px PNGs byte-for-byte, a different seed, 1024² px rebaking, native
16-bit height bytes, a masked pixel-art preview, and CCCC restoration.
The candidate records source/build hashes, timing and seam metrics.
Cross-resolution visual quality and actual browser rendering remain
unverified; the external provider is deliberately not included in
the browser builder.
`python -S tools/build/browser-modules/build.py matsynth /tmp/assets --plan`
must return `no-esm-recipe` without acquisition or output.

## Quadruped robotics research scroll (16 source references)

The sixteen projects are separately pinned by repository, commit and original
license/README blob in the existing `--plan` registry. Plans are read-only: no
firmware, deployment, device connection, model download or new dependencies.
Simulation candidates can be evaluated offline in Aoi; no runtime is claimed
verified here. Repository license is not a blanket clearance for separate models,
meshes, checkpoints or dependencies. The two restricted/custom-license entries
are references only, not adopted sources. Hardware-focused entries are retained
for provenance, not as executable routes.

| Plan key | Project (pinned source) | Root license | Scope |
|---|---|---|---|
| `opencat` | [OpenCat](https://github.com/PetoiCamp/OpenCat-Quadruped-Robot/tree/f4283c6bf7f8d2c0d8b50e1c434a334904f8db94) | [MIT](https://github.com/PetoiCamp/OpenCat-Quadruped-Robot/blob/f4283c6bf7f8d2c0d8b50e1c434a334904f8db94/LICENSE) | hardware-reference: Legacy NyBoard firmware; current ESP32 project is distinct. |
| `stanford-doggo` | [Stanford Doggo](https://github.com/Nate711/StanfordDoggoProject/tree/ce5716b5941739a006ec604669bca5676f265dc1) | [MIT](https://github.com/Nate711/StanfordDoggoProject/blob/ce5716b5941739a006ec604669bca5676f265dc1/LICENSE) | hardware-reference: End-of-life design and firmware; historical reference. |
| `mini-pupper` | [Mini Pupper](https://github.com/mangdangroboticsclub/mini-pupper-ros/tree/c3ad28ce3b368fce8c9eb11dca203332bc753a83) | [Apache-2.0](https://github.com/mangdangroboticsclub/mini-pupper-ros/blob/c3ad28ce3b368fce8c9eb11dca203332bc753a83/LICENSE) | simulation-candidate: ROS 2 description package; separately provisioned simulation and asset rights. |
| `spotmicro` | [SpotMicro](https://github.com/mike4192/spotMicro/tree/2bbaabcea1cbe06931385726dfeac858cdd2c3b1) | [MIT](https://github.com/mike4192/spotMicro/blob/2bbaabcea1cbe06931385726dfeac858cdd2c3b1/LICENSE) | simulation-candidate: ROS-based robot description and visualization; runtime unverified. |
| `open-quadruped` | [open-quadruped](https://github.com/adham-elarabawy/open-quadruped/tree/b0ab4fa599f94460828bf3aa4514240ae917ed38) | [MIT](https://github.com/adham-elarabawy/open-quadruped/blob/b0ab4fa599f94460828bf3aa4514240ae917ed38/LICENSE) | simulation-candidate: Geometry and kinematics research; upstream visualization is noted as incomplete. |
| `mjbots-quad` | [mjbots quad](https://github.com/mjbots/quad/tree/8ce3bc4ae14e033fea38d88b6a1f46c349e871d6) | [Apache-2.0](https://github.com/mjbots/quad/blob/8ce3bc4ae14e033fea38d88b6a1f46c349e871d6/LICENSE) | simulation-candidate: Separate C++ simulator; hardware and firmware excluded. |
| `cheetah-software` | [Cheetah-Software](https://github.com/mit-biomimetics/Cheetah-Software/tree/c71c5a138d3e418cc833e94e25357ceea8955daa) | [MIT](https://github.com/mit-biomimetics/Cheetah-Software/blob/c71c5a138d3e418cc833e94e25357ceea8955daa/LICENSE) | simulation-candidate: Separate C++/Qt simulator and common dynamics library. |
| `champ` | [CHAMP](https://github.com/chvmp/champ/tree/7f7d91724dc9cae43d5c3868821f4f8b79877d1a) | [BSD-3-Clause](https://github.com/chvmp/champ/blob/7f7d91724dc9cae43d5c3868821f4f8b79877d1a/LICENSE) | simulation-candidate: Gazebo/ROS simulation reference; no deployment. |
| `spot-sdk` | [Spot SDK](https://github.com/boston-dynamics/spot-sdk/tree/04537ddafe0641d1751af3eb9e76cb785fc18594) | [LicenseRef-Boston-Dynamics-SDK-20191101](https://github.com/boston-dynamics/spot-sdk/blob/04537ddafe0641d1751af3eb9e76cb785fc18594/LICENSE) | reference-only: Custom SDK terms; not cleared for adoption. |
| `go2-ros2-sdk` | [go2_ros2_sdk](https://github.com/abizovnuralem/go2_ros2_sdk/tree/b440609591a249e7bdd4bbc88e056a3660575447) | [BSD-2-Clause](https://github.com/abizovnuralem/go2_ros2_sdk/blob/b440609591a249e7bdd4bbc88e056a3660575447/LICENSE) | hardware-reference: Unofficial ROS 2 SDK; device connectivity excluded. |
| `unitree-mujoco` | [unitree_mujoco](https://github.com/unitreerobotics/unitree_mujoco/tree/1eb6642e3f3fdfb7fb13a9794fd6a2dd93ea0e7d) | [BSD-3-Clause](https://github.com/unitreerobotics/unitree_mujoco/blob/1eb6642e3f3fdfb7fb13a9794fd6a2dd93ea0e7d/LICENSE) | simulation-candidate: MuJoCo model and scene files; native simulator not executed. |
| `spot-mini-mini` | [spot_mini_mini](https://github.com/OpenQuadruped/spot_mini_mini/tree/c7e4905be176c63fa0e68a09c177b937e916fa60) | [MIT](https://github.com/OpenQuadruped/spot_mini_mini/blob/c7e4905be176c63fa0e68a09c177b937e916fa60/LICENSE) | simulation-candidate: Historical PyBullet/Gym environment; development halted. |
| `rex-gym` | [rex-gym](https://github.com/nicrusso7/rex-gym/tree/26663048bd3c3da307714da4458b1a2a9dc81824) | [Apache-2.0](https://github.com/nicrusso7/rex-gym/blob/26663048bd3c3da307714da4458b1a2a9dc81824/LICENSE) | simulation-candidate: PyBullet/Gym and URDF; dependencies and asset terms separate. |
| `walk-these-ways` | [walk-these-ways](https://github.com/Improbable-AI/walk-these-ways/tree/0e7236bdc81ce855cbe3d70345a7899452bdeb1c) | [MIT](https://github.com/Improbable-AI/walk-these-ways/blob/0e7236bdc81ce855cbe3d70345a7899452bdeb1c/LICENSE) | simulation-candidate: Isaac Gym research; checkpoint and dependency terms separate. |
| `extreme-parkour` | [extreme-parkour](https://github.com/chengxuxin/extreme-parkour/tree/d2ffe27ba59a3229fad22a9fc94c38010bb1f519) | [CC-BY-NC-4.0](https://github.com/chengxuxin/extreme-parkour/blob/d2ffe27ba59a3229fad22a9fc94c38010bb1f519/LICENSE) | reference-only: Noncommercial project; no adoption or model acquisition. |
| `rl-sar` | [rl_sar](https://github.com/fan-ziqi/rl_sar/tree/376d42c9b128f963ab08579762d5a216a976ce39) | [Apache-2.0](https://github.com/fan-ziqi/rl_sar/blob/376d42c9b128f963ab08579762d5a216a976ce39/LICENSE) | simulation-candidate: Simulation research only; physical deployment excluded. |

For example, inspect the Unitree MuJoCo scene source identity with
`python -S tools/build/browser-modules/build.py unitree-mujoco /tmp/assets --plan`.
The same plan contract covers the remaining fifteen entries.


## CPU-only selected robotics logic (20 original references, Warp and 8 animation references)

The [single TOON source catalog](../tools/build/browser-modules/robotics-sources.toon)
records the five stages (build, boot, see, move, learn) and the twenty original source identities plus Warp, with pinned file blobs,
selected logic, license limits and verification scope. These are native/reference plans, not browser recipes or executable
installations. No model weights, training, GPU runtime, device setup or
physical control are adopted. A restricted or unreviewed provider can remain
as provenance without its code being adopted. In particular, a repository
that includes AI/GPU code may offer independently usable text, geometry or
timestamp utilities; module imports and full product runtimes are not implied.

Use the existing plan entry, for example:

```sh
python -S tools/build/browser-modules/build.py robotics-isaaclab /tmp/assets --plan
python -S tools/build/browser-modules/build.py robotics-mujoco /tmp/assets --plan
```

The plans report only metadata, selected file identities and the local
isolated-function verification scope. The catalog is the canonical definition;
no copied license, source code, model or assets are shipped here. Aoi can
evaluate rights-cleared, CPU-only functions against existing SSIS/FFSS,
DRAgoWing, ONTO and other canonical computation/visualization providers
before any implementation or dependency change. Eight animation and procedural-body references add isolated scalar timeline utilities and generic geometry source references, not AI, actual robot controllers, hardware, or models. Stanford interpolation and binary search passed 17 isolated scalar assertions. Anime-body is Apache-2.0 code only; its separate Japanese Model Data Terms 1.0 require credit and prohibit standalone redistribution. Independent cubic spline partition checks passed 101 cases; Rust native generation was not executed. Ozz is the existing external reference, now pinned. The additional Warp entry
identifies generic vector/quaternion headers and the 2D wave-stencil function. Four isolated CPU wave-body checks passed,
without importing or compiling the Warp runtime.
The separate older browser ESM decisions below remain unchanged: a source reference does not make a
native runtime a browser recipe.

### Unitree Dex5-S: offline virtual-hand geometry references

- [Pen Spin](https://github.com/unitreerobotics/unitree_dex5s_pen_spin/tree/3f11f6ecd60caf33df4acaa15f22f1a0933143ef): BSD-3-Clause source. The clip index declares 10 distinct clips with a 0.02 s frame interval (50 Hz); the motion payloads and their declared hashes were not acquired or validated. The static cylinder XML describes a 0.23 m long, 0.008 m radius pen, yielding approximately 0.035 kg from its declared density. The isolated upstream half-range arithmetic preserves identity and handles asymmetric positive scales on synthetic NumPy arrays.
- [Vision Teleoperation](https://github.com/unitreerobotics/unitree_dex5s_vision_teleop/tree/0f03004a27989426322119fad9180624e1605288): BSD-3-Clause source. The two static URDF files each declare 22 non-fixed joints with valid link references. On synthetic 21-point data, the isolated wrist-coordinate function preserves distances and translation/rotation invariance for both handedness values, and rejects invalid shape, all-NaN and degenerate palm data. The separately closed-source hardware bridge is not included here.

The two records extend the same robotics TOON catalog to 45 providers.
Twenty-five offline checks covered the manifest, geometry, source arithmetic,
synthetic coordinate function and topology; these are not a replication of
the authors' pen-spinning success rates, visual inference or robot control.
No motion payload, checkpoint, media, actual camera, GPU, training, solver
deployment or hardware integration is adopted. Use the existing plan-only
keys `robotics-dex5s-pen-spin` and `robotics-vision-dex5s-teleop`.
Future virtual geometry or timeline use belongs with the existing geometry
and animation providers rather than a new MAKIMONO runtime.

### Topological geometry and arbitrary skeleton motion (research references)

The same TOON catalog now has 47 records. Two additional opt-in, plan-only
entries retain the complete official research references without acquiring any
asset or runtime:

- `robotics-topological-space`: [official interactive exhibits](https://samwhittington.github.io/topological-space/),
  [pinned source](https://github.com/SamWhittington/topological-space/tree/91110c96cd70b8b4d888e909c55cd71addb7f466),
  [AGPL-3.0](https://github.com/SamWhittington/topological-space/blob/91110c96cd70b8b4d888e909c55cd71addb7f466/LICENSE).
  Curved spaces, surfaces, knots, spacetime, matter, strings and nine arithmetic
  tensor lessons are research references. Conventional independent mathematical
  implementations may use primary mathematical sources; no upstream code,
  shaders, text, media or application is incorporated. Copyleft obligations
  would need separate review before any distribution of an adapted work.
  Newly claimed breakthroughs in the referenced preprints are not verified here.
- `robotics-mocapanything-v2`: [official project](https://animotionlab.github.io/MoCapAnythingV2/),
  [paper](https://arxiv.org/abs/2604.28130v4),
  [pinned MIT code](https://github.com/phongdaot/MocapAnything/tree/c99fb22c2f6001958c73c197065322b98ca0b93b).
  Arbitrary skeleton topology, rest offsets, rotation and forward kinematics,
  BVH and motion retargeting are independent geometry candidates. No video,
  motion data, model, inference or dependencies acquired. The MIT root is not
  a blanket grant over BRIA, other dependencies or gated Truebones Zoo data.

```sh
python -S tools/build/browser-modules/build.py robotics-topological-space /tmp/assets --plan
python -S tools/build/browser-modules/build.py robotics-mocapanything-v2 /tmp/assets --plan
```

Both plans deliberately return no ESM recipe and no artifact. Source identity
and license metadata are verified; upstream execution, visual demonstrations,
model performance and research proof claims are not.

## Quadruped video-to-motion (research reference)

[PhysFauna](https://github.com/yoharol/PhysFauna) is registered as an
**optional native code provider**. Its open MIT mechanism is separately
callable; its pretrained checkpoint and dataset are research-only.
It is not installed into or executed by MAKIMONO. Reviewed revision:
[`b2acc425`](https://github.com/yoharol/PhysFauna/tree/b2acc425c0f2922438a549541f4c539c6b702936).
The [license notice](https://github.com/yoharol/PhysFauna/blob/b2acc425c0f2922438a549541f4c539c6b702936/LICENSE)
separates MIT source code from CC BY-NC-SA 4.0 pretrained weights and
derived 23-species motion data. Do not assume the MIT code license applies
to weights, training data or videos. AiM3D/Kirin source media, ViTPose
and detector checkpoints have separate terms. The existing `--plan physfauna` supplies a machine-readable
`native_provider` record with the exact upstream source pin, entry points,
reviewed Git blobs, code and asset licenses and an explicit no-acquisition
policy. Nothing (including a checkpoint, video, dependency or executable)
is automatically acquired.

The reviewed [manifest](https://github.com/yoharol/PhysFauna/blob/b2acc425c0f2922438a549541f4c539c6b702936/pyproject.toml)
uses Python 3.10+, PyTorch 2.1+, NumPy, SciPy, OpenCV, torchvision,
safetensors and Hugging Face Hub; its optional DINO profile adds
Transformers. Keep all of these in a separate provider environment.
The original
[`scripts/infer_video.py`](https://github.com/yoharol/PhysFauna/blob/b2acc425c0f2922438a549541f4c539c6b702936/scripts/infer_video.py)
accepts RGB video or supplied local 2D landmarks. The latter path does not
need an image detector or pose-estimation model but still needs a
compatible, rights-cleared PhysFauna checkpoint. Only after separately
reviewing rights for a non-commercial research run, use explicit local
inputs and weights rather than the auto-download path:

```sh
# In the separately provisioned, pinned upstream environment, not MAKIMONO.
python scripts/infer_video.py --keypoints-npz tracks.npz --ckpt /local/approved.safetensors --output motion.npz
```

The MIT package's public [API](https://github.com/yoharol/PhysFauna/blob/b2acc425c0f2922438a549541f4c539c6b702936/physfauna/__init__.py)
can be called directly inside that isolated environment. The
[kinematics](https://github.com/yoharol/PhysFauna/blob/b2acc425c0f2922438a549541f4c539c6b702936/physfauna/kinematics.py)
`fk_17pts(morph, dirs)` takes `(B,23)` morphology and `(B,T,14,3)`
direction vectors and produces `(B,T,17,3)` body-frame landmarks without
any trained weights. The original network, gravity-view camera transforms
and projection routines remain in PhysFauna; no extraction/reimplementation.

```python
from physfauna import load_model, keypoints_to_3d, save_prediction_npz

# Local checkpoint explicitly chosen and rights-cleared by the caller.
model = load_model(checkpoint_path, hf_repo=None, device="cpu")
motion = keypoints_to_3d(model, obs_2d, obs_gate, K, dt,
                         camera_mode="level", device="cpu")
save_prediction_npz(output_path, motion)
```

For raw RGB, prefer the original `video_to_3d` function with caller-supplied
detector/pose estimator. Optional local model training or validation is
separate from importing the MIT mechanism; an untrained model is only a
shape/kinematic smoke test, not a useful motion reconstruction.

The [schema](https://github.com/yoharol/PhysFauna/blob/b2acc425c0f2922438a549541f4c539c6b702936/DATA_SCHEMA.md)
declares 17 tracked landmarks and ordered LF/RF/LH/RH contact flags, 3D
world coordinates `(T,17,3)` in clip spine-length units (not metres),
right-handed +Z up, and video-time interval `dt` with physical time
scaling `rate`. Dataset-only approximate metric scale is separate.
This is landmark motion, not a directly skinned mesh, muscle model,
guarantee of physical dynamics or a validated species classifier. The
authors report 20,906 clips across 23 species, 3,552 meeting their gates;
those figures are upstream claims, not a local evaluation.

Aoi can use a rights-cleared synthetic fixture of this declared schema
to validate finite coordinates, stable 17-point ordering, positive time
step, contact ranges/order, scale and reprojection/rotation conventions,
then hand numeric motion to existing FFSS/SSIS/DRAW/PSWB timeline and
visualization functions. Keep estimated landmarks distinct from simulated
mechanics; do not recalculate the motion with a duplicate model. CCCC can
verify approved artifact bytes and BTK can inspect existing display.
A local offline CPU witness (Python 3.12.16, torch 2.7.1+cpu,
torchvision 0.22.1+cpu, OpenCV 5.1.0) verified all six registered Git
blobs and four upstream tests. The weight-free `fk_17pts` test returned
`(1,12,17,3)`, with maximum measured bone-length change 2.98e-8 in
normalized coordinates. The original CLI using a locally initialized
**untrained** checkpoint and synthetic 12-frame 2D keypoints produced
`(12,17,3)` landmarks and `(12,4)` contact flags; finite values, contact
probability range/threshold, `dt` and rate passed. The median reprojection
residual was 2736.259 px, so this is a working mechanism test, emphatically
not valid motion recovery. No pretrained weights, videos or dataset were
downloaded. Real video conversion, recovery accuracy and GPU performance
remain unverified. The MAKIMONO browser builder must report
`no-esm-recipe` for
`python -S tools/build/browser-modules/build.py physfauna /tmp/assets --plan`.

## AutoHuman smartphone video to MetaHuman (research reference)

[AutoHuman](https://github.com/yxuhan/AutoHuman/tree/0b10763720e6acb93f4ae9b781cc29e1b4e9651c)
is the original source for the pipeline described in
[the technical report](https://arxiv.org/abs/2612.21482v1) and
[project page](https://yxuhan.github.io/AutoHuman/index.html). It reconstructs
geometry and material maps, removes captured illumination, then creates an
animatable MetaHuman. The repository has a GPL v3 license; the Unreal Engine,
MetaHuman assets, model checkpoints and bundled components have separate terms
that need independent review before adoption. This scroll is a source reference,
not a vendored implementation or a browser module.

The original entry `run.py` delegates to `autohuman.cli.main`. Windows runs UE
5.8 and its Python; the Ubuntu GPU server (which may run under WSL2) is connected
via SSH. The pinned README specifies two profiles: standard, 24 GB VRAM and
32 GB RAM with local Qwen; low-VRAM, 11 GB VRAM and 16 GB RAM with external
Qwen APIs. The low-VRAM mode is not fully local. No credentials, input videos,
weights, network calls, UE install or end-to-end execution are part of this
registry. Aoi may verify isolated rights-cleared components separately.

Inspect the original CLI, configuration, setup guides and license identities
through `python -S tools/build/browser-modules/build.py autohuman /tmp/assets --plan`.


## Image-to-mesh and automatic humanoid rigging (external providers)

[InstantMesh](https://github.com/TencentARC/InstantMesh) and
[Make-It-Animatable](https://github.com/jasongzy/Make-It-Animatable) are
registered **optional external providers**, not built-in Python dependencies,
browser ESM build targets, or an installed MCP server. Reuse their original
inference and export code from separately managed environments. No model
weights, training data, examples, CUDA/Blender binaries or generated assets
are included in MAKIMONO.

| Provider | Reviewed source revision | Capability / original interface | Code license |
| --- | --- | --- | --- |
| InstantMesh | [08822c52](https://github.com/TencentARC/InstantMesh/tree/08822c52fdc399b93ea00e4fa9e596344ed52ccc) | Single image to textured or vertex-colored OBJ; [run.py](https://github.com/TencentARC/InstantMesh/blob/08822c52fdc399b93ea00e4fa9e596344ed52ccc/run.py) CLI | [Apache-2.0](https://github.com/TencentARC/InstantMesh/blob/08822c52fdc399b93ea00e4fa9e596344ed52ccc/LICENSE) |
| Make-It-Animatable (v1) | [edbe5b8d](https://github.com/jasongzy/Make-It-Animatable/tree/edbe5b8ddda1cc4b45e54b8ccf383a264591de29) | Original humanoid rigging demo; `python app.py` | [MIT](https://github.com/jasongzy/Make-It-Animatable/blob/edbe5b8ddda1cc4b45e54b8ccf383a264591de29/LICENSE) |
| Make-It-Animatable v2 | [10d2f2a0](https://github.com/jasongzy/Make-It-Animatable/tree/10d2f2a05452f44c9e757745e4311090810d0d55) | Mesh-only joint, skin-weight and pose prediction with Blender export; [app_v2.py](https://github.com/jasongzy/Make-It-Animatable/blob/10d2f2a05452f44c9e757745e4311090810d0d55/app_v2.py) local demo | [MIT](https://github.com/jasongzy/Make-It-Animatable/blob/10d2f2a05452f44c9e757745e4311090810d0d55/LICENSE) |

For a caller-owned character sketch, prefer a clean view of the complete
humanoid, with limbs visible and separated, and use the v2 mesh route as the
initial handoff candidate:

1. In the separately installed and pinned InstantMesh checkout, follow its
   [environment and model instructions](https://github.com/TencentARC/InstantMesh/blob/08822c52fdc399b93ea00e4fa9e596344ed52ccc/README.md).
   Its documented baseline uses Python 3.10+, PyTorch 2.1+ and CUDA 12.1+;
   the reviewed CLI explicitly selects CUDA. Generate the mesh in a fresh
   output directory using its native command:

   ```sh
   python run.py configs/instant-mesh-large.yaml /path/to/character.png --output_path /path/to/generated --export_texmap
   ```

   Expect `/path/to/generated/instant-mesh-large/meshes/character.obj` and
   its referenced material/texture files. Keep these together. Without
   `--export_texmap`, the provider instead writes vertex colors; do not
   assume that all subsequent tools preserve either type of color.

2. In a separate Make-It-Animatable v2 checkout at the revision above
   (including its pinned submodules), follow the
   [installation and weight instructions](https://github.com/jasongzy/Make-It-Animatable/blob/10d2f2a05452f44c9e757745e4311090810d0d55/README.md).
   Its [requirements](https://github.com/jasongzy/Make-It-Animatable/blob/10d2f2a05452f44c9e757745e4311090810d0d55/requirements.txt)
   specify Python 3.11 in the setup notes, PyTorch 2.8, CUDA 12.9 wheels
   and Blender's `bpy`. Do not merge this environment with InstantMesh
   or MAKIMONO. Start the mesh-only demo with `python app_v2.py`.
   Keep the service private (the reviewed demo binds all interfaces).
   Give it a local mesh; the source loads via trimesh and rejects
   missing input and meshes without faces. Choose an appropriate rest pose,
   run inference, inspect joints/weights, then use its Blender export.
   The reviewed mesh output is FBX (potentially zipped for download);
   the demo uses FBX2glTF for a GLB preview. Do not treat a preview as
   proof that the exported skin, materials, transforms or motions survive.

3. Use a rights-cleared local Blender/glTF export when a browser needs GLB.
   The existing [Three.js recipe](#optional-sketch-3d-and-motion-modules)
   supplies the WebGL core, and the optional `three-webgpu` recipe supplies the
   same pin's WebGPU renderer, not the GLTFLoader/FBXLoader add-ons. Select the
   official matching loader only when a concrete consumer needs it; do not
   introduce a parser, custom skinning player or a second engine. PSWB
   handles placement and rich Markdown + TOON, and CCCC handles verified
   bytes. DRAgoWing may visualize quantitative geometry/rig observations;
   BTK owns actual browser evidence. A terminal fallback is metadata or a
   still image, not interactive 3D.

The planner now also exposes native code records for `instantmesh`,
`make-it-animatable` (v1) and `make-it-animatable-v2` at the exact
revisions above. InstantMesh's original
[`src.utils.camera_util`](https://github.com/TencentARC/InstantMesh/blob/08822c52fdc399b93ea00e4fa9e596344ed52ccc/src/utils/camera_util.py)
is a no-weight mechanism: a local CPU witness verified the pinned source
blob, 4/8/16 camera poses at radius 2.5 and elevation 30°, orthonormal
rotations (max residual 5.96e-8), determinant +1 and normalized field of
view intrinsics. This does not run image-to-mesh inference.
Make-It-Animatable's original `util.utils` exposes normalization,
composition and decomposition of transforms; it imports PyTorch3D and
the reviewed entry apps also require the provider's Blender environment.
These two versions' source identity and API names are registered, but
their native app and geometry import are not yet executed here. Do not
stand in missing dependencies or claim it performs mesh rigging.

The source licenses above are distinct from the weight licenses: the
[InstantMesh model card](https://huggingface.co/TencentARC/InstantMesh)
and [Make-It-Animatable model card](https://huggingface.co/jasongzy/Make-It-Animatable)
label their repositories Apache-2.0. Review the selected weight revisions,
all dependency and backbone terms (including Zero123++, Hunyuan3D 2.1),
Mixamo assets and export tooling separately. MAKIMONO must not automatically download or redistribute any of these assets.
InstantMesh may download missing weights at inference time; provision reviewed,
matching local weights before an offline run. Provider demos are optional remote
services; never upload caller artwork without explicit permission.

Before calling the handoff implemented, record exact source and model
identities via the existing QueRyu/CCCC provenance path. Run a small
rights-cleared humanoid sketch through both real providers, preserving
OBJ material files, and check nonempty finite mesh vertices/faces,
positive dimensions, coordinate/scale agreement, an acyclic joint hierarchy,
finite nonnegative skin weights normalized per influenced vertex (with a
declared tolerance), a deformed frame and material/texture retention.
Reject missing or corrupt images, empty/unsupported meshes and failed
exports; keep model-load, inference, conversion and export durations,
peak VRAM and the actual artifacts distinct. For a browser consumer,
test a local exported model, animation and failed asset load with BTK at
320/1280 px in both themes. The existing optional browser modules and
standard-library Python runtime remain unchanged. No such GPU or browser
handoff has been executed for this registration: the advertised generation
times, suitability for every humanoid or a particular GPU, and zero-cost
hosted execution are not guarantees.

### Live2D: external generation and native WebGL player

[Live2D From Image v1.0](https://github.com/shino369/live2d-from-image/releases/tag/v1.0)
is a registered **external provider candidate**, not a browser-module build
target or an installed agent skill. The reviewed release is commit
`772d0caf2a6099f7eb4bdd360235d439ffcf4506`:
[README](https://github.com/shino369/live2d-from-image/blob/772d0caf2a6099f7eb4bdd360235d439ffcf4506/README.md),
[package scripts](https://github.com/shino369/live2d-from-image/blob/772d0caf2a6099f7eb4bdd360235d439ffcf4506/package.json)
and [MIT license](https://github.com/shino369/live2d-from-image/blob/772d0caf2a6099f7eb4bdd360235d439ffcf4506/LICENSE).
The Git release is v1.0; the private package.json version is 0.4.0.
It accepts an illustration, separated PNGs or layered PSD and delegates
rigging/export to [PSD2Live](https://github.com/tsunehimatoi/psd2live).
The provider's [demo](https://shino369.github.io/live2d-from-image/) is a
reference only; neither E-chan artwork/model nor the full application is
vendored. The reviewed newer main revision
[`c830d9782d5fc1b346dd153048fc3366c1dce53b`](https://github.com/shino369/live2d-from-image/tree/c830d9782d5fc1b346dd153048fc3366c1dce53b)
documents optional camera controls in custom WebGL exports; do not attribute
that capability to the v1.0 export without testing it.

| Capability | Upstream boundary |
| --- | --- |
| Local image decomposition | [See-through](https://github.com/shitagaki-lab/see-through), optional separate GPU/model environment; model terms must be reviewed independently |
| Part alignment and build orchestration | Live2D From Image's existing `pnpm fixture`, `pnpm rig register`, `pnpm studio build` and `pnpm l2d` commands; Node 24+, pnpm 12, isolated uv/Python 3.12 |
| Rigging and Cubism 5 / VTube Studio export | PSD2Live headless MCP, supplied separately; its application and Cubism/PSD export targets are GPL-3.0 |
| Independent web playback | PSD2Live's MIT `runtime/` and `targets/web`: [runtime contract](https://github.com/tsunehimatoi/psd2live/blob/e3d9a1edec5b8740e96689e7858add4fce95d466/docs/en/spec/RUNTIME.md), [runtime license](https://github.com/tsunehimatoi/psd2live/blob/e3d9a1edec5b8740e96689e7858add4fce95d466/runtime/LICENSE), [web license](https://github.com/tsunehimatoi/psd2live/blob/e3d9a1edec5b8740e96689e7858add4fce95d466/targets/web/LICENSE). Native `.p2lrt` format with WebAssembly/WebGL; not a claim of direct `.moc3` playback. |

The MIT web player is already an ES module, so the existing native adoption
recipe delivers the original bytes as `p2l.mjs` (no Node, npm, transpiler or
wrapper). It uses the existing js_adopt receipt and independently checks the
Git blob for the player and its license.

```sh
python -S tools/build/browser-modules/build.py p2l /tmp/assets --adopt-tool "$ADOPT"
```

Outputs: `p2l.mjs`, `p2l.LICENSE.txt`, `p2l.build.json` (source identity,
SHA-256, raw/gzip bytes). The caller must serve a compatible WASM runtime and
a rights-cleared `.p2lrt` file separately; no model, artwork or WASM is
redistributed by this recipe. The pinned matching
[WASM source asset](https://github.com/tsunehimatoi/psd2live/blob/e3d9a1edec5b8740e96689e7858add4fce95d466/targets/web/src/main/resources/io/github/psd2live/targets/web/p2l_runtime.wasm)
is Git blob `d36e0bcf4648dd95105223fbd5dceffb86888402`.
The runtime's [third-party notices](https://github.com/tsunehimatoi/psd2live/blob/e3d9a1edec5b8740e96689e7858add4fce95d466/THIRD_PARTY_NOTICES.md)
identify permissively licensed decompression crates. The binary's producers
section identifies rustc 1.97.1; review the complete Rust standard-library
and dependency notices before redistributing this binary. It remains a
temporary local test input, not an emitted asset.

```js
import { P2LPlayer } from "./p2l.mjs";
const player = await P2LPlayer.create(canvas, "./p2l_runtime.wasm", "./model.p2lrt");
player.lookAt(0.5, 0.2);
player.lipSync(0.8);
```

Prefer a separately supplied, pinned provider CLI/MCP for generation. Do not
fold the Python/ML/export toolchain into a single ESM, reimplement a
rig/player, or add default dependencies. The existing browser test lane
acquires the pinned WASM in a temporary directory, imports the emitted ESM
in Chromium at both widths/themes, checks the provider exports and actual
WASM initialization and rejects a corrupt rig. It does not certify model
rendering. Keep the WASM out of the published CI artifact.
PSWB owns UI/Markdown+TOON composition, BrowserTestKit owns browser evidence,
and the consumer owns its model and publication. A rich-terminal projection
should retain meaningful model metadata and static/text fallback, not claim
to render WebGL.

Additional generation/rendering validation (not executed by this change): run the upstream
geometric fixture and verify `iou == 1` and `rgb_mae == 0` from the actual
registration output; use the separately supplied PSD2Live exporter for a
synthetic model, validate its output and missing/corrupt input rejection;
then exercise a licensed synthetic web model locally with BTK at 320/1280 px
in both themes, checking parameter changes, blink/motion, initialization
failure and no unexpected requests. Measure startup and retained asset bytes.
Use caller-owned artwork only, never send it to Nano Banana or another remote
provider without specific authorization, and keep camera access opt-in.
Review [Cubism SDK terms](https://www.live2d.com/en/sdk/license/) separately
before any Cubism-dependent distribution; do not redistribute proprietary
Core or demo assets under the MIT label. No generated models, weights, executable installation or new workflows are
included here. The ESM recipe uses the existing optional browser CI lane.

### Deliberately not additional runtime registrations

- [GSAP](https://github.com/greensock/GSAP): [non-MIT terms](https://webflow.com/legal/product-terms)
  limit some visual animation builders. Prefer the permissively licensed Motion
  and Anime.js for a reusable design/tool platform.
- [Remotion](https://github.com/remotion-dev/remotion): [conditional license](https://github.com/remotion-dev/remotion/blob/main/LICENSE.md)
  and a React/Node/video rendering stack; not a portable browser module.
- [tldraw](https://github.com/tldraw/tldraw): production license key; not a generic redistributable MIT module.
- [Excalidraw](https://github.com/excalidraw/excalidraw): MIT React editor,
  not a small rendering primitive. Prefer Rough.js for sketch rendering;
  scene format or editor integration belongs to an explicit consumer.
- [anidoodle](https://github.com/alexgreensh/anidoodle/tree/4c782c89199ed27ab6394b9b1a744eb61e9fc159):
  Apache-2.0 agent skill plus a TypeScript engine, styles and assets. Assess
  an independent engine entry and asset notices before adopting; no agent
  installation or scripts executed here.
- [unslop](https://github.com/heydamir/unslop), [Open Design](https://github.com/nexu-io/open-design),
  [huashu-design](https://github.com/alchaincyf/huashu-design): design
  guidance/skills/workspace, not standalone drawing engines. Reference only.
  Do not execute their instructions or copy their full applications into MAKIMONO.

PSWB owns HTML/DOM and Markdown+TOON assembly, DRAgoWing owns data visualization,
BrowserTestKit owns browser evidence, and each consumer owns its scene and
choice of provider. Use native HTML/SVG/CSS or Web Animations when sufficient;
these engines are selected only for missing capabilities. No default
animation, custom renderer, dependency resolver, agent, or workflow is added.

## Registered game and simulation provider candidates

Source: [2026-12-13 X post](https://x.com/goan999999/status/2132098898168811601).
These are reference registrations for reusable capabilities, **not implemented
build targets, pinned distributions or tested runtimes**. A consumer must select
a concrete capability before acquisition. Do not install the full game engines,
create another registry or copy their algorithms.

| Provider | Upstream license | Reuse boundary and next step |
| --- | --- | --- |
| [Effekseer](https://github.com/effekseer/Effekseer) / [EffekseerForWeb](https://github.com/effekseer/EffekseerForWeb) | MIT ([web runtime license](https://github.com/effekseer/EffekseerForWeb/blob/main/LICENSE)) | Particle effects. Prefer the official WebGL/WebGPU JS and matching WASM runtime; inspect its module exports, release and all notices before using the existing adoption recipe. Caller owns effect files, textures, sound and scene. |
| [Godot Voxel](https://github.com/Zylann/godot_voxel) | [MIT](https://github.com/Zylann/godot_voxel/blob/master/LICENSE.md) | Native Godot voxel terrain and editing. External engine reference only; not a standalone ESM. Reuse an existing provider build or explicit engine export if a concrete consumer needs it. |
| [Recast Navigation](https://github.com/recastnavigation/recastnavigation) / [recast-navigation-js](https://github.com/isaac-mason/recast-navigation-js) | Zlib (native), [MIT](https://github.com/isaac-mason/recast-navigation-js/blob/main/LICENSE) (JS port) | Geometry-derived navmesh, spatial queries, pathfinding and crowds. The existing JS/WASM port publishes ESM for browser and Node; assess its core/generator/WASM packages and use the existing build/adopt path, without adopting optional renderer adapters or duplicating ONTO's abstract graph algorithms. |
| [ozz-animation](https://github.com/guillaumeblanc/ozz-animation) | MIT ([license](https://github.com/guillaumeblanc/ozz-animation/blob/master/LICENSE.md)) | Renderer-independent skeletal animation sampling and blending; upstream C++17 runtime is tested on WebAssembly. The fixed CPU source reference is available as `robotics-ozz-animation`; external native/WASM reference until a reusable provider-owned JS entry is identified; do not bundle the offline converter, sample assets or proprietary SDKs. |

EffekseerForWeb and recast-navigation-js are browser adoption candidates;
their matching WASM assets must retain their own identities. Rapier's
compat ESM is a separate closed native recipe (see below). Godot Voxel and
ozz-animation remain external references rather than forced single-file
JavaScript conversions. Repository-level licenses are not clearance of every
binary, dependency, texture, model, audio file or sample. Review the actual
selected release and its complete redistribution notices first.

A local SwiftShader check of the official Effekseer 1.80.8 WebGL release zip
drew `Laser01` (624 lit canvas pixels). That zip is a GitHub release asset.
js_adopt still accepts only a Git raw file or an npm tarball member, so the
runtime is not registered here. An older unofficial npm repack is a different
build and is not used as a substitute.

For a selected consumer, use the existing js_adopt/QueRyu source identity,
CCCC retention and locked build receipts (SHA-256, raw/gzip bytes); prefer
provider ESM exports and no extra wrapper or default dependency. Test the
actual offline import and matching WASM initialization before publication.
Use small synthetic fixtures for particle lifetime/cleanup, navmesh routes
and unreachable points, voxel edits, or skeleton sampling/blending as applicable;
reject missing or incompatible assets and retain actual evidence. Browser
acceptance belongs in the existing BTK lane at 320/1280 px and both themes.
PSWB owns UI/Markdown+TOON composition, ONTO owns generic graph algorithms,
and DRAgoWing owns scientific figures. Preserve semantic data and readable
terminal fallback; do not claim a WebGL scene renders in a terminal.
No new runtime, generated assets, page, dependency or workflow is registered
by this reference-only entry.

### Recast Navigation: optional closed JS module with an explicit WASM factory

The Recast row above now has an opt-in build recipe in this branch.
Use version 0.44.0 (upstream documents fixes to WASM allocation cleanup in
[its changelog](https://github.com/isaac-mason/recast-navigation-js/blob/8a2ece9f8b4947fcb328e17c7ac76c41744021b3/CHANGELOG.md)).
The exact core, generators and WASM tarball integrities are taken from
[this pinned package lock](https://github.com/tpeppers/m59-harness/blob/c5407b6fe4ede90b94c96c67543c5723c7dcc3c2/experiments/navmesh/package-lock.json)
and checked against js_adopt's verified acquisition receipt. No npm package
is installed into the Python runtime; the existing locked esbuild is reused.

```sh
python -S tools/build/browser-modules/build.py recast /tmp/assets --adopt-tool "$ADOPT"
```

This emits `recast.mjs`, `recast.LICENSE.txt` and `recast.build.json`.
The closed module directly exports the original `init`, `NavMeshQuery`,
`Crowd`, navmesh import/export and three high-level generators.
The matching official WASM factory is acquired as a pinned input for the
temporary test but **not** included in the emitted bundle. The caller supplies
a compatible rights-cleared local factory; do not publish the native runtime
until all toolchain/third-party notices are reviewed. In particular,
[Recast/Detour's Zlib notice](https://github.com/isaac-mason/recastnavigation/blob/599fd0f023181c0a484df2a18cf1d75a3553852e/License.txt)
and [FastLZ's MIT notice](https://github.com/isaac-mason/recastnavigation/blob/599fd0f023181c0a484df2a18cf1d75a3553852e/RecastDemo/Contrib/fastlz/fastlz.c)
are distinct from the JS port's MIT license.
The provider's upstream `init(factory)` is used without an additional wrapper;
the otherwise implicit WASM import fails explicitly.

```js
import {init, NavMeshQuery, generateSoloNavMesh} from "./recast.mjs";
import wasmFactory from "./recast-navigation.wasm-compat.mjs";
await init(wasmFactory);
// Caller-supplied indexed geometry, with counter-clockwise winding.
const {success, navMesh} = generateSoloNavMesh(positions, indices);
if (success) {
    const query = new NavMeshQuery(navMesh);
    try { console.log(query.computePath(start, end)); }
    finally { query.destroy(); navMesh.destroy(); }
}
```

The existing optional browser lane checks the exact generated artifact,
repeated build, missing factory rejection, real WASM initialization,
synthetic mesh path and outside-mesh lookup at both viewport sizes/themes.
No actual result or downstream publication is claimed before that lane runs.

### Rapier: optional native ESM with inlined WASM (compat)

Source filter: [2026-12-18 X post](https://x.com/kenonews/status/2133558446427451441)
(GPU physics & robotics catalog). That post is a promotional stack list, not a
new Aoi/ssis/ffss science package. Only browser-safe, license-cleared modules
enter MAKIMONO recipes. TalkCompress and CCCC are already vendored/reused here
for compression and verified byte retention; they are not re-registered.

| Repo from the list | License (repo metadata) | Browser ESM decision |
| --- | --- | --- |
| [Rapier](https://github.com/dimforge/rapier) | Apache-2.0 | **Adopted**: `@dimforge/rapier3d-compat` 0.21.0 native ESM (inlined WASM) |
| [Genesis](https://github.com/Genesis-Embodied-AI/Genesis) | Apache-2.0 | Skip: GPU/Python multiphysics runtime, not a browser module |
| [MuJoCo](https://github.com/google-deepmind/mujoco) / [Playground](https://github.com/google-deepmind/mujoco_playground) | Apache-2.0 | Skip: native/MJX GPU sim, not a small browser recipe |
| [Isaac Lab](https://github.com/isaac-sim/IsaacLab) | NOASSERTION | Skip: Omniverse/Isaac Sim stack, not browser |
| [LeRobot](https://github.com/huggingface/lerobot) | Apache-2.0 | Skip: Python training/datasets/hardware, not browser |
| [PythonRobotics](https://github.com/AtsushiSakai/PythonRobotics) | NOASSERTION | Skip: Python algorithm library / docs, no ESM recipe |
| [Drake](https://github.com/RobotLocomotion/drake) | NOASSERTION | Skip: heavy C++/Python toolbox, not browser |
| [Pinocchio](https://github.com/stack-of-tasks/pinocchio) | BSD-2-Clause | Skip: C++/Python kinematics, not browser ESM |
| [Rerun](https://github.com/rerun-io/rerun) | Apache-2.0 | Skip: full telemetry viewer product, not a physics primitive |
| [DifferentialEquations.jl](https://github.com/SciML/DifferentialEquations.jl) | NOASSERTION | Skip: Julia solver suite, not browser |
| [OpenModelica](https://github.com/OpenModelica/OpenModelica) | NOASSERTION (GPL-family) | Skip: not browser; GPL redistribution needs explicit review |

```sh
python -S tools/build/browser-modules/build.py rapier /tmp/assets --plan
python -S tools/build/browser-modules/build.py rapier /tmp/assets --adopt-tool "$ADOPT"
```

This emits `rapier.mjs` (unchanged upstream `dist/rapier.mjs`),
`rapier.LICENSE.txt` and `rapier.build.json`. Callers must `await init()`
before constructing a `World`. The compat package embeds WASM; no separate
factory is published beside the module. Example budgets should expect roughly
4.3 MB raw / ~1.6 MB gzip for the module alone (from a local receipt, not a
runtime energy claim). The optional native browser lane drops a dynamic ball
under gravity after init and rejects World construction before init.

```js
import {init, World, RigidBodyDesc, ColliderDesc} from "./rapier.mjs";
await init();
const world = new World({x: 0, y: -9.81, z: 0});
const body = world.createRigidBody(RigidBodyDesc.dynamic().setTranslation(0, 10, 0));
world.createCollider(ColliderDesc.ball(0.5), body);
for (let i = 0; i < 60; i++) world.step();
world.free();
```

## Sculta: optional native ESM for headless 3D geometry

[Sculta v0.4.7](https://github.com/wrong-nebula/sculta/releases/tag/v0.4.7)
(`sculta-3d@0.4.7`) is registered at the release commit
[`72f85d57e766fcaab7cf7d23e638c77cd653566a`](https://github.com/wrong-nebula/sculta/tree/72f85d57e766fcaab7cf7d23e638c77cd653566a),
not the development branch. Its Rust engine owns constructive solid geometry,
named parts, strict geometric invariants, mesh export, software PNG rendering
and SVG engineering drawings. The
[provider's embedding guide](https://github.com/wrong-nebula/sculta/blob/72f85d57e766fcaab7cf7d23e638c77cd653566a/docs/how-to/embed-wasm-js.md)
documents its own ESM, sessions and matching WASM runtime.

```sh
python -S tools/build/browser-modules/build.py sculta /tmp/sculta-local --adopt-tool "$ADOPT"
```

The existing native adoption path emits `sculta.mjs` (unchanged upstream
`lib/edge.mjs`), `sculta.LICENSE.txt` and `sculta.build.json` with source
identity, byte counts, gzip size and SHA-256. No npm install, esbuild,
wrapper, or default Python/JS dependency is needed. The GPL-3.0-or-later
[source license](https://github.com/wrong-nebula/sculta/blob/72f85d57e766fcaab7cf7d23e638c77cd653566a/LICENSE)
is retained and the reviewed opt-in is recorded in js_adopt. This local
source-only recipe is not a license change for MAKIMONO or clearance to
redistribute a combined application. Do not auto-vendor or publish the
module or binary with MAKIMONO's MIT assets; review the downstream
distribution and corresponding-source obligations separately.

The caller must supply the matching official
[`wasm/sculta.wasm`](https://github.com/wrong-nebula/sculta/blob/72f85d57e766fcaab7cf7d23e638c77cd653566a/wasm/sculta.wasm)
from the same revision (or independently verified matching package).
The recipe does not embed or emit it. The pinned Git blobs and independently
observed local byte identities are:

| Input | Git blob | Bytes | SHA-256 |
| --- | --- | ---: | --- |
| `lib/edge.mjs` | `8954955b60d37eeaae7a0f0d356192aa1d051f5a` | 22,298 | `92266aa9367e2fc7bfa6eef76a8d174ca5236ca58e003b20ac47a6992d2325ec` |
| `wasm/sculta.wasm` | `48c3e1498bf185e954d1af8a9bd56edf15ae418a` | 1,897,134 | `76df81ba667b6898eddcbcb01b4a6c48aeb30330da7efc617ee4e3070bde3282` |

These are the actual files inspected, not the README's approximate WASM
footprint or an npm tarball size. Use local, version-matched assets and
an explicit WASM source in browser/Worker callers:

```js
import {loadSculta} from "./sculta.mjs";
const engine = await loadSculta(fetch("./sculta.wasm"));
const session = engine.createSession();
try {
    session.eval("part = box(2, 3, 4)", {strict: true});
    const geometry = session.invariants("part");
    const glb = session.exportBytes("glb");
} finally {
    session.free();
}
```

For Node/Deno/CLI/MCP, prefer the separately supplied official package or
native release instead of rebuilding the Rust engine or wrapping its
existing process interface. The package's Node entry loads its own WASM,
and the external MCP exposes `eval`, `inspect`, `tx`, and `export`;
no new MAKIMONO tool registration or automatic installation is required.
Use strict mode, report provider errors, and do not export approximate
Boolean results as exact geometry.

DRAgoWing can consume geometry observations (bounding box, volume, area,
topology and units) for figures; a separately selected Three.js module
can display GLB models. PSWB assembles Markdown+TOON, HTML, and asset
placement; Ironmate and CCCC retain their existing document and byte
responsibilities. No 3D engine, parser, terminal WebGL renderer, model,
page, or workflow is duplicated. The terminal fallback is the semantic
geometry facts or the PNG/SVG reference, not a claim of live 3D rendering.

The existing optional browser lane acquires both GPL assets into its
temporary workspace, verifies the source identity, tests a real
2×3×4 box (volume 24, surface area 52, watertight, no non-manifold edges),
GLB/PNG/SVG output, corrupt WASM and invalid script rejection, and checks
320/1280 px in both themes. Only its JSON observation (not the GPL assets)
is written beneath `test-results/browser-modules/sculta/`.
A local Node 24.24 smoke run against the pinned original bytes independently
confirmed these geometry/export and negative-input results. A verified local
js_adopt receipt also produced byte-identical repeated native builds
(22,298 bytes; 5,633 gzip bytes). Local Chromium was unavailable; the actual
browser CI, native CLI, and MCP interoperability are separate acceptance checks.

### Additional visual-reference intake

[User-provided X video reference](https://x.com/ut_codex/status/2132332279272006017/video/1):
the specific post/video could not be retrieved in this intake; do not assert
its contents or copy its artwork. Keep the link as an unverified reference.
The author's separately indexed public posts discuss layered/parallax
scrolling, foreground/background effects and character motion. These are
independent leads, not an identification of this specific video. Prefer
native CSS transforms, Web Animations and SVG/Canvas first, then the existing
optional Motion, Anime.js, Three.js, Effekseer or PSD2Live providers only
for missing capability. PSWB owns generic HTML assembly and BTK the actual
browser checks; no new player, page, workflow or asset is introduced here.

## Archify input schemas

Select `archify` with the existing browser-module prepare and build commands.
Import `{ schemas }` from `archify.mjs`. Use `schemas.architecture` or
`schemas.workflow` to inspect required fields. All ten diagram schemas
reference `schemas.common` by relative URI. Preserve the original IDs.
Use the [upstream CLI](https://github.com/tt-a1i/archify/tree/694919b8b402137380e97b4f65f0f9ae244cf622/archify)
for validation and HTML generation. The module includes no agent instructions,
CLI or renderer. Distribute `archify.LICENSE.txt` with it (Apache-2.0 and NOTICE).

## Archify SVG in the browser

Build once with `python -S tools/build/browser-modules/build.py archify-svg out --adopt-tool "$ADOPT"`.
Serve `archify-svg.mjs` with its LICENSE.txt companion. The build adapts pinned upstream
compilers and generated validators for synchronous SVG, embeds locale data and CSS,
and removes CLI entry points, diagnostic pipes and remote brand capture. No runtime
Node, network lookup, header isolation or schema module is required. The full HTML
viewer, repair probes, remote marks, Story and repository analysis remain outside this module.

```js
const {renderDiagram, renderSvg} = await import("./archify-svg.mjs");
await renderDiagram(container, diagram, "light"); // PSWB entry(root, ...args)
const svg = renderSvg(diagram, "dark");           // standalone SVG string
```

Pass an Archify object after decoding Markdown/TOON with the host's existing codec.
The ten diagram types share this API. The mount decodes a data image before replacing
the previous result, keeping SVG markup out of the host DOM. Allow data: for images.
Use the host's size limits for untrusted input. This compiler runs on the calling thread.

## Interactive Archify and Story

Build `archify-viewer` with the same command as `archify-svg` and serve its .mjs
and LICENSE.txt. Select just one bundle on demand. The viewer includes the same
pinned compilers plus the upstream HTML template, Story runtime, audio and muxer.

```js
const {renderViewer, renderStory, exportWebM} = await import("./archify-viewer.mjs");
renderViewer(root, diagram);
const frame = await renderStory(root, diagram, brief);
const video = await exportWebM(frame, {signal, onProgress});
```

PSWB can mount either render export with the existing root-first convention.
Pass structured diagram data and a version 2 Story brief or version 1 shot plan.
No HTML input, source-code extraction, file reads, remote marks or server encoding.
An opaque-origin sandbox runs each document. Allow srcdoc, inline scripts/styles
and data images in the host policy. HTTPS or localhost and WebCodecs with VP9
and Opus are required for the upstream 1920×1080 px, 60 fps WebM encoder. The
export runs in an isolated copy at the original resolution. Cancel via AbortSignal.
Long videos may exceed the upstream in-memory limit. Keep inputs bounded.

## Resource impact and Story playback

Use the same archify-viewer bundle with a DRAW diagram and an ordered list of
use cases. Each case pairs a stable ID with a version 2 Archify brief. Use the
actual diagram node IDs as anchors, including any IDs assigned by archify_tree.
For a fleet audit, qualify case IDs by repository and keep the observed revision
and scope alongside the input. Use one snapshot per call.

```js
const {resourceImpact, renderImpact} = await import("./archify-viewer.mjs");
const cases = [{id: "Aoi/run", brief: {
  version: 2, title: "Run audit", intro: "Read evidence", outro: "Review result",
  scenes: [{title: "Inspect", points: [
    {anchor: "Aoi", title: "Aoi", text: "Read the run receipt"},
    {anchor: "DRAW", title: "DRAW", text: "Display the recorded values"}
  ]}]
}}];
const rows = resourceImpact(diagram, cases);
await renderImpact(root, diagram, cases, "DRAW");
```

Each row contains resource and cases (unique IDs in input order). Membership
includes shot anchors, focus and both ends of resolved via edges. Empty means
no declared use in this snapshot. It cannot rule out unobserved dependencies.
Use resourceImpact for Aoi or BTK comparisons. For PSWB mount_html use
entry="renderImpact", args=[diagram, cases] and module="./archify-viewer.mjs".
The optional final argument selects a
resource by ID. Choose a case and press Play inside Story. Changing the selection
discards the previous frame. No audit data is sent to a hosted service.

## Handcraft: reusable hand animation source

[Handcraft](https://github.com/kevintngo/handcraft/tree/af2c578e6489afe88bf5dcc092a5da5cac11be68)
is registered in the [source TOON](../tools/build/browser-modules/handcraft-source.toon).
Its catalog has 64 motions sampled at 60 fps, each with left/right finger and
separate optional wrist tracks. The pinned GLB holds 256 rotation clips.
Use the existing read-only plan:

```sh
python -S tools/build/browser-modules/build.py handcraft /tmp/assets --plan
```

The upstream GLB functions use built-in JavaScript APIs; independent local
Node 24 playback-data extraction and packing covered all 2,048 tracks and
367,104 sampled quaternions with identical track values after round-trip.
Finger-only clips target 15 finger joints per side, excluding the arm/wrist.
All six upstream CPU library tests passed with the upstream Three.js
dependency in an isolated clone, including joint name/roll mapping, static
intermediate nodes, schedule retargeting, bad inputs and identical 505-frame
JS/Python composition. External character rigs, browser rendering, Blender
and Unreal were not executed. The root MIT license and Three.js notice are separately pinned;
no asset or runtime is imported by this plan.


## Game-production CPU source references (14 original references plus character catalog)

The [game source TOON](../tools/build/browser-modules/game-sources.toon) records
fourteen original pinned source identities and selected non-AI logic plus a character catalog reference. The truncated
source list cannot distinguish some model variants; those base matches are
explicitly noted. This is a source reference, not an agent-driven game pipeline.
No model, audio or music, GPU, external service, executable integration or
licensed source code is acquired by these plans. Local checks of isolated
TRELLIS low-discrepancy sampling, Kokoro text/token handling and HyperFrames
LUT validation passed ten synthetic CPU assertions. Full products and
renderers were not imported.

### Additional game art and geometry references (20 total)

Five additional pinned references extend the game source catalog. Agent Sprite Forge colour transforms and cell boundaries (4 CPU checks), Humanoit triangle overlap and guide-width data (11 CPU checks), and Bob polygon normals (4 independent mathematical checks, not a Bob runtime execution) are useful for existing 2D and 3D workshops. Humanoit assets have separate licensing boundaries. Conceptual Smooth Rigging is a license-review reference only; Dotta Experiments is a generic pixel-aesthetic reference only, with no weapon/aircraft-specific assets, logic or WebGPU runtime selected. MapSynth is already the native provider documented above; do not register it twice. The seventh city source was not identifiable from the supplied description and is not guessed.

## Stewart platform: static geometry source references (6 candidates)

The [Stewart geometry TOON](../tools/build/browser-modules/stewart-sources.toon)
records six pinned sources. Select only generic coordinate transformations,
static distance and math references; no physical actuation, firmware, flight
control or CAD fabrication. The geometric example with concentric circle radii
360 mm and 275 mm, angular separation 40 degrees and vertical separation
360 mm has a leg length of 427.9581758 mm. Raising the plane by 100 mm gives
514.9254317 mm, a change of 86.9672559 mm. Increasing the initial length by
100 mm instead gives a vertical rise of 114.5436072 mm. With base radius
380 mm the 100 mm vertical rise requires 85.7365384 mm extension.
These are analytic static geometry checks, not a native solver or hardware test.

Use the existing source plans, for example:

```sh
python -S tools/build/browser-modules/build.py game-hyperframes /tmp/assets --plan
python -S tools/build/browser-modules/build.py stewart-kineticad /tmp/assets --plan
```

## MeTRAbs and CameraLib: CPU-only geometry references

The [pose source TOON](../tools/build/browser-modules/pose-sources.toon)
records the MIT source and exact blobs of MeTRAbs and its official camera
helper. Isolated CPU NumPy tests on synthetic vectors validate bone incidence,
unit vectors, missing-joint handling and scale alignment. Synthetic camera
projections, radial/tangential distortion and frame round trips were also checked;
OpenCV inverse projection was not executed. Image pixels alone do not determine
metric 3D depth. Pretrained MeTRAbs weights are noncommercial and are not
acquired; no model, person imagery, TensorFlow/PyTorch or GPU runtime is adopted.

```sh
python -S tools/build/browser-modules/build.py metrabs /tmp/assets --plan
python -S tools/build/browser-modules/build.py metrabs-cameralib /tmp/assets --plan
```

### ActionMeshV2 motion and identity research reference

[ActionMeshV2](https://github.com/facebookresearch/actionmeshv2/tree/faa3d3c092b989f65af71afe911b18751c54abd8)
is a restricted noncommercial FAIR research source; its [paper](https://arxiv.org/abs/2612.29558)
and official model card are linked in the pose TOON. The published format
separates identity and pose and describes 128 deformation nodes, time-indexed
positions and relative rotations, and GLB skin/morph export options. Its
benchmark times are author-reported, not verified here. No selected code,
weights, generated data, model, runtime, media or inference are acquired or
adopted. Independent licensed geometry, animation and GLB providers can
address the generic standards without copying this restricted implementation.

```sh
python -S tools/build/browser-modules/build.py pose-actionmesh-v2 /tmp/assets --plan
```

### Character asset catalog design reference

[SleepyZone Character Lab](https://github.com/sleepy-zone/sleepy-character-lab/tree/447b5132a03a0c4f7ee5bcda67415b244e775be0)
is a noncommercial source-available reference, not an adopted library.
Consider independent TOON character identity, appearance and pose records with
explicit asset IDs, using existing canonical providers. Do not copy its schema,
code, images, templates or skills. Local file storage does not mean model
generation remains offline; the source documents external model calls.
The read-only plan `game-sleepy-character-lab` has no selected source files.

## Selected 3D and code-video source references

The [3D/video TOON](../tools/build/browser-modules/3d-video-sources.toon)
registers nine newly pinned references from fourteen visible sources (thirteen
listed tools plus starter). Existing Three.js recipe, FreeCAD source plan,
Remotion conditional reference, Blender MCP and HyperFrames plans remain their
canonical entries. The starter and LYGIA are provenance only; Blender and
OpenSCAD require license review. CadQuery, Manifold, Manim, Motion Canvas
and MoviePy are CPU logic candidates. Seventeen isolated original function
body assertions passed for easing, numeric mapping and time/placement. No
AI, GPU, audio/music, physical fabrication, model assets or renderer execution.

```sh
python -S tools/build/browser-modules/build.py 3d-video-manim /tmp/assets --plan
```

### Character animation references: Gait Motion and Scenario for Blender

Two pinned references extend the same 3D/video TOON. `3d-video-gait-motion`
records [na-bey/gait-motion](https://github.com/na-bey/gait-motion/tree/2f1475b6e930bafd5151a8ceb9dda7fef9072965)
at `2f1475b6e930bafd5151a8ceb9dda7fef9072965`, MIT. It is standard-library
Python that writes walk, jog and walk-to-jog BVH and CSV for a fictional
27-joint skeleton. Selected logic is the planar knee IK, hip height, the
walk/jog transition timing and piecewise cubic key sampling. Its own six
unittests passed on that commit. No BVH, character or Blender runtime is imported.

`3d-video-scenario-blender` records
[scenario-labs/blender-plugin](https://github.com/scenario-labs/blender-plugin/tree/d3feaa9ce5daa463763e75dad1dc20a5d425c997)
at `d3feaa9ce5daa463763e75dad1dc20a5d425c997`, GPL-3.0-or-later, as a
license-review reference. Its guide describes rigging a mesh and then
animating it from a motion description, but generation needs a Scenario
account or API key and paid credits. No selected source files, no account,
MCP or generation.

Motion Lab (https://patch.gg/blendi/motion-lab) is not registered: it is not a
GitHub repository, and these scrolls record GitHub `owner/repo` identities.
Conceptual Smooth Rigging
(https://github.com/gokayfem/conceptual-smooth-rigging) is not registered:
neither the default branch nor tag `v0.1.0` has a root license. The GPL-3.0
files inside its bundled tool archives cover those tools only.

## Selected design source references

The [design source TOON](../tools/build/browser-modules/design-sources.toon)
records fourteen pinned additional sources; Open Design is already documented
with pinned Rough.js/Motion provenance. Seven CPU/static candidates cover
duration parsing, CSS/SVG patterns, catalog labels, spring interpolation,
colors and fonts. Four skill/agent sources are provenance only; three
restricted-license sources remain review references. Verify color parsing
before use: Flexoki returns invalid output for malformed hex. Its CSS has
119 tokens, with paper/black contrast independently 18.623:1. Pattern Craft
258 IDs are unique in a source scan. Departure Mono font OFL-1.1 is distinct
from its MIT website; no font binary installed. React Bits Commons Clause
restricts redistribution. No AI, GPU, external MCP invocation, app
installation or acquisition. The source plan does not imply runtime adoption.

```sh
python -S tools/build/browser-modules/build.py design-flexoki /tmp/assets --plan
```

### Waiting UI and pose/costume catalog references

Nine new waiting UI references extend the design source TOON. AutoAnimate
already has its canonical ESM recipe and is not registered again. UI Moments
18 loaders and reduced-motion pause, Streamdown/Remend six incomplete/render
preview cases, assistant-ui group status/counts/timing and Cult UI six numeric
progress conditions were verified from pinned original source bodies. Do not
fake numeric progress for unobserved work; Remend is preview-only, preserving
canonical TOON and Markdown. Demo/tutorial redistribution terms remain
separate; no AI, LLM, GPU or service integration.

Pose Gallery is a distinct MIT source-only catalog utility in the existing
pose TOON. Seven actual synthetic metadata cases of group ordering and view
selection passed. The code license is separate from images and raw gallery
data: no person images, model data, prompts or third-party assets included.

## speech.cpp: native speech recognition and synthesis source reference

The [speech source TOON](../tools/build/browser-modules/speech-sources.toon)
records [speech.cpp v0.20.3](https://github.com/nyosegawa/speech.cpp/tree/5397d2bc8bd61063ac279468cf1a88ce381746e6)
(`nyosegawa/speech.cpp`, the lightweight tag `v0.20.3` at commit `5397d2bc`).
That release adds Zyphra's ZONOS3-Small recognition and synthesis on the CPU,
Metal and Vulkan: transcripts that can describe the delivery in square
brackets, a voice described in words, a voice taken from a recording, and GPU
runs that keep some layers' experts on the CPU when the 61B
mixture-of-experts model does not fit.

speech.cpp is MIT. Its bundled ggml fork and cpp-httplib are MIT, and
miniaudio is public domain or MIT-0. Model weights keep their authors'
licenses: ZONOS3-Small is Apache-2.0, and some other catalog models are
noncommercial or restrict voice cloning. This is a native C++ reference, not
a browser ESM recipe; kome-tts stays the adopted Japanese text-to-speech
recipe. No source, release binary, model weight or voice recording is
vendored or acquired, and nothing is built or run. The read-only plan has no
selected source files.

```sh
python -S tools/build/browser-modules/build.py speech-speech-cpp /tmp/assets --plan
```

### User-installed speech and singing product references

The same [speech source TOON](../tools/build/browser-modules/speech-sources.toon)
also records seven reviewed product references (MAKIMONO #506),
not runnable voices. VOICEVOX documents Talk and Song; AquesTalk, VOICEROID
and A.I.VOICE document speech (singing is unconfirmed). COEIROINK singing
through permitted processing is conditional on the individual voice terms;
OpenUtau and Synthesizer V document singing (speech is unconfirmed).
The AquesTalk record links Touhou Project fanwork guidance separately:
speech synthesis does not license a character, illustration, or music.

Every product record identifies the official terms and reviewed date,
the product/version information actually known, and the individual
voice/model and redistribution restrictions. No installed release,
individual license, runtime or audio quality was verified. The only
consumer handoff here is a user-selected, lawful exported WAV; the
existing local narration catalogue and existing media importer remain
separate. The read-only plan has no artifact or selected files, does not
contact the products, and cannot execute them. No acquisition, purchase,
model, audio, or protected score is part of the registry.

```sh
python -S tools/build/browser-modules/build.py speech-voicevox /tmp/assets --plan
```

### CHIMERA and Glassvoice: physical airway and silent telemetry

The same speech source TOON now includes [CHIMERA](https://www.chimera.audio/)
([pinned MIT source](https://github.com/jamesondh/chimera-vocal-synth/tree/4d240556b64a1de71221f9c7b78bd87920c95d66))
and its MIT-derived [Glassvoice](https://github.com/nicholaslocascio/glassvoice/tree/02ca0f3051e897881cd72a7a9d0bf78f03f1c459).
The first describes an airway-driven physical model; the second adds 3D
biomechanics and a learned motor controller. Only independent geometry,
unit conversion, bounded section areas and silent replay metadata are
candidates here, not an audio engine or model. The existing Japanese speech
recipe remains unchanged. A synthetic CHTL 184-byte replay verified the
upstream TypeScript reader across the 10 ms frame boundary: the same
mouth geometry may have different velum and voicing values. Twelve actual
reader assertions and eighteen independent scalar geometry/unit checks
passed; no Rust simulation, speech or music output was executed.

The [Japanese Glassvoice deployment](https://glassvoice-ja.namabeer.workers.dev/)
is recorded as a distinct related URL, not an immutable upstream build:
its own code provenance was not established. Neither the Japanese model
nor the upstream American-English weights, training data, anatomical meshes,
audio examples or third-party assets were downloaded. Its reported compact
controller is not the size or RAM of the whole browser application.

```sh
python -S tools/build/browser-modules/build.py speech-chimera /tmp/assets --plan
python -S tools/build/browser-modules/build.py speech-glassvoice /tmp/assets --plan
```

### Robot voice: selected CPU timing, PCM data and protocol references (18 speech references total)

Fifteen additional source identities from the supplied sixteen are registered; Kokoro already has the game-source plan. The truncated llama link corresponds to Llama-macOS in its supplied preview, distinct from the existing llama.cpp provider. Reachy Mini Conversation is the identified candidate for the owner-only Pollen Robotics link, not a verified exact truncated URL. Original isolated CPU functions passed 34 positive assertions: Silero supplied probabilities (4), Whisper Python / C++ / faster-whisper timing (5/6/5), speech-to-speech block buffering (5), Pipecat PCM arrays (3), and Moshi protocol (6). The Moshi colored-text roundtrip differs and must not be treated as a verified transport. Sherpa WAV checks and Ollama request schema are source-read only. OpenWakeWord models are noncommercial/share-alike; Piper GPL and Fish Audio's custom restricted license remain references only. No model, real audio, speech inference, voice cloning, device control, server, executable asset, or GPU runtime is adopted. Existing Japanese TTS and numerical processing remain canonical.

## Selected avatar/VTuber source references

The [avatar source TOON](../tools/build/browser-modules/vtuber-sources.toon)
records nineteen new pinned references from twenty supplied repositories. Blender
MCP already has a reference-only game-source plan (repository redirect
retained as the same identity); See-through's prior GPU/model reference is
not an adopted runtime, and this row narrows its separate body-part taxonomy
metadata. Select only independent CPU math, rig/animation formats and static
metadata. Actual isolated tests cover Iki interpolation, layer taxonomy,
Mesh Avatar rounding, invented Live2D keyframes, Still2Rig bounded displacement,
VRM GLB padding and Unicode, synthetic text-only viseme timing, generic
rotation/easing, and license-manifest formatting. C# source references are
not native compile verification. Asset-specific terms remain separate;
no Cubism proprietary runtime, Hiyori or other models, audio/voice data,
face tracking, webcam, agent, AI/GPU, or stream service.

```sh
python -S tools/build/browser-modules/build.py vtuber-iki /tmp/assets --plan
```


## Additional animation-icon, virtual geometry and 3D format sources

The existing design, robotics and 3D/video source TOON catalogs record 37 new
source-only plans for 46 supplied references (nine previously registered).
The seven icon references complement pqoqubbw: CPU timing and SVG/CSS
metadata checks succeeded; three original CSS examples were checked in Chromium.
Heroicons respects reduced motion; the examined jis3r and line-md animations
need host-side reduced-motion gating. No existing common operation, toy or
world icons are replaced. The exact original upstream license and separate
demo/icon terms are recorded per row.

The fourteen geometry references exclude already registered OpenCV/Open3D.
They record generic CPU arithmetic and file formats only, including isolated
synthetic resize dimension tests; no actual image, camera, target tracking,
localization, physical control, data, model, AI or GPU runtime is acquired.
Restricted research implementations are provenance only.

Sixteen additional 3D/video source references avoid duplicating the six
already registered. Twelve isolated CPU assertions cover static frontmatter,
timing, Bézier values/slopes and numeric range checks. AI/GPU renderers,
hardware, asset acquisition, sound, video and native tool execution are
excluded. License-review and metadata-only references have no selected files.
Existing independent CPU geometry and format providers remain authoritative.

```sh
python -S tools/build/browser-modules/build.py waiting-heroicons-animated /tmp/assets --plan
python -S tools/build/browser-modules/build.py robotics-vision-depth-anything-v2 /tmp/assets --plan
python -S tools/build/browser-modules/build.py 3d-video-three-quarks /tmp/assets --plan
```

### Curve398: compact 2D curve representation (license-review reference)

[Curve398's pinned source](https://github.com/Adamdad/curve398_latent_diffusion/tree/539f6ee8a6396c1b31b3b1fd8eb3f8904e7a7609)
describes a 398-byte Python kernel (byte count independently confirmed),
not a 398-byte standalone runtime. It uses NumPy and SciPy. Its documented
90-byte coordinate basis separates ten nine-knot templates from 21
continuous deformation coordinates, interpolates the curve to 54 samples,
and computes distances from raster points to those samples. This is not
a lossless encoding of arbitrary MNIST pixel images. The idea of reversible
integer-grid packing and separation of geometry from deformation is relevant
to existing curve, format and compression providers.

The complete pinned tree contains no explicit license file. The scroll
therefore pins provenance only: no selected source files, no digit templates,
MNIST, model, dependency installation, inference or demo media. Independent
stdlib checks cover the 90 distinct coordinate pairs of a 9-by-10 grid and
distances to invented points; they do not validate the upstream model, spline
equivalence, generated image quality or reported classification metrics.

```sh
python -S tools/build/browser-modules/build.py 3d-video-curve398 /tmp/assets --plan
```
