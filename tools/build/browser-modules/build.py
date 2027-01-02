"""Generate optional, single-file browser ES modules from selected providers.

The Tone entry is extracted from PSWB at a13b029d159bc381e8fea7b4c0ab09d3f5c9834c.
ExcelJS and Plotly use verified upstream browser distributions, not Python or Node reimplementations.
3Dmol, fflate, 🧮 Temml, 🏹 Flechette, 🔢 numpy-ts and 🤗 Transformers.js are already native ES modules: they are
delivered byte for byte, without Node. 🎨 Shiki is bundled from the same npm lock as Tone, into one build-time highlighter.
The sampled voices' recordings (🎸 🎹 🎻 …) are delivered as folders of files beside the Tone module, for its Sampler voices.
🦆 DuckDB-Wasm is its main-thread module bundled closed (duckdb) plus its engine folder (duckdb-eh: Worker and .wasm);
🤗 ONNX Runtime's engine for Transformers.js is the onnxruntime-web folder.
WebGPU is an optional browser connection; a missing adapter leaves WebGL, Canvas, or text.
Three.js WebGPU is the same pinned Three.js release, bundled separately from the WebGL module.
Run npm ci --ignore-scripts here before bundling Tone, Shiki, ExcelJS, Plotly, pixelsprite, aseprite, formframe, three-webgpu or cvat-canvas. No runtime
installation, independent downloader, player, spreadsheet engine, molecular renderer or Pages UI lives here.
"""
from __future__ import annotations

import argparse, base64, gzip, hashlib, json, math, os, re, runpy, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
_cli = runpy.run_path(str(ROOT / "makimonolib/vendor_support.py"))["load_cli_args"]()


def _archify_entry(original):
    """Keep upstream IDs and relative references intact, including shared definitions."""
    schemas = {}
    for _, destination in ADOPTED["archify"]["files"].values():
        if destination.endswith(".schema.json"):
            filename = Path(destination).name
            schemas[filename.removesuffix(".schema.json")] = json.loads(original.with_name(filename).read_bytes())
    return "export const schemas = " + json.dumps(schemas) + ";"


def _formframe_entry(original):
    """Project the provider's job inputs only. FormFrame owns validation and rendering."""
    schema = json.loads(original.read_bytes())
    operations = {}
    for ref in schema["oneOf"]:
        definition = schema["$defs"][ref["$ref"].removeprefix("#/$defs/")]
        properties = definition["properties"]
        name = properties["op"]["const"]
        if name in operations or definition["additionalProperties"] is not False:
            raise ValueError("unexpected FormFrame operation definition")
        operations[name] = {"fields": [key for key in properties if key != "op"],
                            "required": [key for key in definition["required"] if key != "op"]}
    return "export const operations = " + json.dumps(operations) + """;
for (const spec of Object.values(operations)) {
    Object.freeze(spec.fields);
    Object.freeze(spec.required);
    Object.freeze(spec);
}
Object.freeze(operations);

const record = value => value !== null && typeof value === "object" &&
    [null, Object.prototype].includes(Object.getPrototypeOf(value));
export function jobJSON(op, fields = {}) {
    if (typeof op !== "string" || !Object.hasOwn(operations, op))
        throw new TypeError("Unknown FormFrame operation");
    if (!record(fields))
        throw new TypeError("Expected FormFrame job fields");
    const spec = operations[op];
    const job = {op};
    for (const key of Object.keys(fields)) {
        if (!spec.fields.includes(key)) throw new TypeError("Unknown field for " + op + ": " + key);
        job[key] = fields[key];
    }
    for (const key of spec.required)
        if (!Object.hasOwn(job, key)) throw new TypeError("Missing field for " + op + ": " + key);
    return JSON.stringify(job, function (key, value) {
        const raw = this[key];
        if (["undefined", "function", "symbol"].includes(typeof value) ||
            (raw !== null && typeof raw === "object" && (raw !== value || (!Array.isArray(raw) && !record(raw)))) ||
            (typeof value === "number" && (!Number.isFinite(value) ||
                (Number.isInteger(value) && !Number.isSafeInteger(value)))))
            throw new TypeError("Invalid JSON value for " + key);
        return value;
    });
}
"""


# Exact ExcelJS npm identity comes from Ironmate's existing package-lock.
# Plotly 4.1.2 is the version declared by DRAgoWing's static_svg.py
# (DRAgoWing's own stdlib static SVG renderer).
# The official release commit and original Git blobs are fixed independently
# of the js-adopt receipt; no npm Plotly dependency tree is installed.
# Recast's three exact package integrities come from the pinned downstream
# lock linked in docs/browser-modules.md. The runtime is a temporary test
# input; the module calls the provider's existing init(factory) boundary.
_RECAST_ORIGINS = {
    "core": {"source": "npm", "package": "@recast-navigation/core", "version": "0.44.0", "license": "MIT",
             "tarball_integrity": "sha512-N4YO9JBXrGFf3LkrhXmABa7pEwLHvq/gq6o7pLKKu5A4JAp+A5y/9424ps3cVpO1m7ibh3zlXmeewTut9LeXQw=="},
    "generators": {"source": "npm", "package": "@recast-navigation/generators", "version": "0.44.0", "license": "MIT",
                   "tarball_integrity": "sha512-i2N/sCfuq7IJcSuMmHuX2Uer6oonr9PzFZTrPpwS/e2t+ZpVLHb3DHFY9evKrL2X8diO7sDUDBOpTfW/4Nwucw=="},
    "wasm": {"source": "npm", "package": "@recast-navigation/wasm", "version": "0.44.0", "license": "MIT",
             "tarball_integrity": "sha512-VNv7xv50cFCdsGd2LdQWZqtLcWXB7nyi4Ilq9t5GMn3GEfCmJEbbeZWSXX5Mgdc4yj71QueTv15V7hPDAQ9gaw=="},
}

_CINETIC_EXPORTS = ("expo", "logScale", "approach", "settle", "mix", "stagger", "lerpBox",
                    "sec", "clamp", "rand", "speedOf", "accel", "landBlur", "onTwos", "carry")


def _cinetic_entry(original):
    """Select complete independent declarations from the blob-verified kit, excluding Remotion."""
    lines = original.read_text(encoding="utf-8").splitlines()
    # Inclusive source ranges at the pinned blob. Include CRIT_HALF used by settle.
    ranges = ((20, 20), (53, 53), (72, 76), (83, 87), (195, 195), (215, 238),
              (252, 258), (266, 271), (283, 307))
    parts = [line for start, end in ranges for line in lines[start - 1:end]]
    if tuple(re.findall(r"^export const (\w+)", "\n".join(parts), re.M)) != _CINETIC_EXPORTS:
        raise ValueError("unexpected Cinetic motion declarations")
    return _node("-e", "process.stdout.write(require('node:module').stripTypeScriptTypes("
                 "require('node:fs').readFileSync(0,'utf8')))", stdin="\n".join(parts))


def _animate_css_entry(original):
    """Expose CSS text without changing the DOM on import."""
    return "export default " + json.dumps(original.read_text(encoding="utf-8")) + ";"


ADOPTED = {
    # The provider's small form-glyph recognizer, not the Japanese OCR model or datasets.
    "kana-power-number": {
        "origin": {"source": None, "repository": "tsuyoshi-otake/kana-power-context", "license": "Apache-2.0",
                   "ref": "68e701e70dee8042fdd3ac5bb34bc07bdd3331f5"},
        "files": {"kana-power-number": ("ocr/latin.js", "assets/kana-power-number/ocr/latin.js"),
                  "kana-power-number-data": ("ocr/latin-data.js", "assets/kana-power-number/ocr/latin-data.js"),
                  "kana-power-number-models": ("web/models.js", "assets/kana-power-number/web/models.js"),
                  "kana-power-number-packed": ("web/packed.js", "assets/kana-power-number/web/packed.js"),
                  "kana-power-number-license": ("LICENSE.txt", "assets/kana-power-number/LICENSE.txt"),
                  "kana-power-number-notice": ("NOTICE.txt", "assets/kana-power-number/NOTICE.txt")},
        "git_blobs": {"kana-power-number": "a8bf6fdf7d63bf46c8b7a99257ba4b325b59f052",
                      "kana-power-number-data": "92859336e7e7e4579a94c0d7149923e71c64e1fa",
                      "kana-power-number-models": "ed6f8e3549b51305bc4b73bd5f874c46b7147222",
                      "kana-power-number-packed": "706b17d5fc5de831714f6e40d3dacb2610a2ec41",
                      "kana-power-number-license": "d645695673349e3947e8e5ae42332d0ac3164cd7",
                      "kana-power-number-notice": "4b7b223efb3c3223a8f32ef57f165c387f0f2e95"},
        "notices": ("kana-power-number-notice",),
        "output": "kana-power-number.mjs", "exports": ("readLatin",),
        "entry": "export {readLatin} from './assets/kana-power-number/ocr/latin.js';\n",
    },
    # Image-only Japanese single-glyph SDK: keep the original relative Worker/model layout; no camera, language or form SDK.
    "kana-power-single": {
        "origin": {"source": None, "repository": "tsuyoshi-otake/kana-power-context", "license": "Apache-2.0",
                   "ref": "68e701e70dee8042fdd3ac5bb34bc07bdd3331f5"},
        "files": {
            "kana-power-single": ("sdk/single.js", "assets/kana-power-single/single.js"),
            "kana-power-single-license": ("LICENSE.txt", "assets/kana-power-single/LICENSE.txt"),
            "kana-power-single-notice": ("NOTICE.txt", "assets/kana-power-single/NOTICE.txt"),
            "kana-power-single-web-conv-wasm": ("web/conv.wasm", "assets/kana-power-single/web/conv.wasm"),
            "kana-power-single-ocr-picture-js": ("ocr/picture.js", "assets/kana-power-single/ocr/picture.js"),
            "kana-power-single-web-single-json": ("web/single.json", "assets/kana-power-single/web/single.json"),
            "kana-power-single-models-packed-single-power_ascii-kpc": ("models/packed/single/power_ascii.kpc", "assets/kana-power-single/models/packed/single/power_ascii.kpc"),
            "kana-power-single-models-packed-single-fold5-kpc": ("models/packed/single/fold5.kpc", "assets/kana-power-single/models/packed/single/fold5.kpc"),
            "kana-power-single-models-packed-single-hi_5-kpc": ("models/packed/single/hi_5.kpc", "assets/kana-power-single/models/packed/single/hi_5.kpc"),
            "kana-power-single-web-worker-js": ("web/worker.js", "assets/kana-power-single/web/worker.js"),
            "kana-power-single-web-character-js": ("web/character.js", "assets/kana-power-single/web/character.js"),
            "kana-power-single-web-image-js": ("web/image.js", "assets/kana-power-single/web/image.js"),
            "kana-power-single-web-models-js": ("web/models.js", "assets/kana-power-single/web/models.js"),
            "kana-power-single-web-packed-js": ("web/packed.js", "assets/kana-power-single/web/packed.js"),
            "kana-power-single-web-vision-js": ("web/vision.js", "assets/kana-power-single/web/vision.js"),
        },
        "git_blobs": {
            "kana-power-single": "59167a081e7bb0fcc5bbbff86cd7068851ce94cc",
            "kana-power-single-license": "d645695673349e3947e8e5ae42332d0ac3164cd7",
            "kana-power-single-notice": "4b7b223efb3c3223a8f32ef57f165c387f0f2e95",
            "kana-power-single-web-conv-wasm": "5198defcee4f469423d38a38ebc3ed9ef8f8f91b",
            "kana-power-single-ocr-picture-js": "56cee90de3bde3d4913d6d41a0684540ba6a8725",
            "kana-power-single-web-single-json": "097a03128adb75d3fc6a3b6049713b489b167171",
            "kana-power-single-models-packed-single-power_ascii-kpc": "a1d67a0b1d9b3bcc84f3b9ac00adb7283693f9c3",
            "kana-power-single-models-packed-single-fold5-kpc": "f8b91e1e7c1ba4a19db02a43ac1a40fbe365d647",
            "kana-power-single-models-packed-single-hi_5-kpc": "5980b4881eb2204a9e6b29c173200a3e3f9c130c",
            "kana-power-single-web-worker-js": "efaedf1aec6cad70fd7fcb3f38faa264a7614186",
            "kana-power-single-web-character-js": "d09d8e0c0b6cc6f858feb1d907f43a2ab37a7df9",
            "kana-power-single-web-image-js": "055ba2d24b264661870277a2caed06d4df05b53a",
            "kana-power-single-web-models-js": "ed6f8e3549b51305bc4b73bd5f874c46b7147222",
            "kana-power-single-web-packed-js": "706b17d5fc5de831714f6e40d3dacb2610a2ec41",
            "kana-power-single-web-vision-js": "c46eb241b6f70faeb7a02ee3e922e03a5bb9da83",
        },
        "notices": ("kana-power-single-notice",),
        "output": "kana-power-single", "folder": True,
    },
    # ✋ 21 points of a hand, found on the device. This release on purpose: from some later one on (1.5.0 is the first read that does) the bundle posts usage
    # metrics to Google every minute, and nothing in its options turns that off. 0.10.35 asks only for the paths it is given (docs/ar-tracking-providers.md).
    "hand-landmarker": {
        "origin": {"source": "npm", "package": "@mediapipe/tasks-vision", "version": "0.10.35", "license": "Apache-2.0",
                   "tarball_integrity": "sha512-HOvadwVRE6JC+45nyYhmnywnr5h/J8KZvOeUNVOG9q/0875pZgItznFB9bRTvLc264YSJqiZ1NsIpCStJw/egg=="},
        "origins": {"hand-landmarker-license": {"source": None, "repository": "google-ai-edge/mediapipe", "license": "Apache-2.0",
                                                "ref": "f8ef212d5c962c0e853db7e59d217056b187084b"}},
        "files": {"hand-landmarker": ("vision_bundle.mjs", "assets/hand-landmarker/vision_bundle.mjs"),
                  "hand-landmarker-loader": ("wasm/vision_wasm_internal.js", "assets/hand-landmarker/vision_wasm_internal.js"),
                  "hand-landmarker-wasm": ("wasm/vision_wasm_internal.wasm", "assets/hand-landmarker/vision_wasm_internal.wasm"),
                  "hand-landmarker-license": ("LICENSE", "assets/hand-landmarker/LICENSE")},
        "git_blobs": {"hand-landmarker": "f2aa30d27d064478102154e46cbf7f31ebfc8859",
                      "hand-landmarker-loader": "164a2410225ffc8479fe3d57bf8ab04ff5af4827",
                      "hand-landmarker-wasm": "7ca3e0582b3bf153fbdbb46ea63d683a1537814a",
                      "hand-landmarker-license": "0e03e3911e0ac02c72ed527b34efe250f0fb9bef"},
        # The weights have no npm or Git home: Google's own versioned address (not "latest"), by size and SHA-256. Apache-2.0 by its model card.
        "models": {"hand_landmarker.task": ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task",
                                            7819105, "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1")},
        "output": "hand-landmarker", "folder": True,
    },
    # 🧍 33 points of a body, found on the device: the same held-back release and the same reason as hand-landmarker above.
    "pose-landmarker": {
        "origin": {"source": "npm", "package": "@mediapipe/tasks-vision", "version": "0.10.35", "license": "Apache-2.0",
                   "tarball_integrity": "sha512-HOvadwVRE6JC+45nyYhmnywnr5h/J8KZvOeUNVOG9q/0875pZgItznFB9bRTvLc264YSJqiZ1NsIpCStJw/egg=="},
        "origins": {"pose-landmarker-license": {"source": None, "repository": "google-ai-edge/mediapipe", "license": "Apache-2.0",
                                                "ref": "f8ef212d5c962c0e853db7e59d217056b187084b"}},
        "files": {"pose-landmarker": ("vision_bundle.mjs", "assets/pose-landmarker/vision_bundle.mjs"),
                  "pose-landmarker-loader": ("wasm/vision_wasm_internal.js", "assets/pose-landmarker/vision_wasm_internal.js"),
                  "pose-landmarker-wasm": ("wasm/vision_wasm_internal.wasm", "assets/pose-landmarker/vision_wasm_internal.wasm"),
                  "pose-landmarker-license": ("LICENSE", "assets/pose-landmarker/LICENSE")},
        "git_blobs": {"pose-landmarker": "f2aa30d27d064478102154e46cbf7f31ebfc8859",
                      "pose-landmarker-loader": "164a2410225ffc8479fe3d57bf8ab04ff5af4827",
                      "pose-landmarker-wasm": "7ca3e0582b3bf153fbdbb46ea63d683a1537814a",
                      "pose-landmarker-license": "0e03e3911e0ac02c72ed527b34efe250f0fb9bef"},
        # The Lite weights, likewise: Google's own versioned address (not "latest"), by size and SHA-256. Apache-2.0 by its model card.
        "models": {"pose_landmarker_lite.task": ("https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task",
                                                 5777746, "59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a")},
        "output": "pose-landmarker", "folder": True,
    },
    # 🔳 A QR code written and read in the page: qrcode-generator (it mixes digit and byte segments in one code), qr's reader
    # (a camera frame or a photo; tilt and blur) and fflate's zlib, which takes a preset dictionary (CompressionStream does not).
    "qr": {
        "origin": {"source": "npm", "package": "qrcode-generator", "version": "2.0.4", "license": "MIT",
                   "tarball_integrity": "sha512-mZSiP6RnbHl4xL2Ap5HfkjLnmxfKcPWpWe/c+5XxCuetEenqmNFf1FH/ftXPCtFG5/TDobjsjz6sSNL0Sr8Z9g=="},
        "origins": {
            "qr-license": {"source": None, "repository": "kazuhikoarase/qrcode-generator", "license": "MIT",
                           "ref": "83b7e8fe3fddd3b0368dbafd6ce56995bd25e3c8"},
            **dict.fromkeys(("qr-reader", "qr-reader-core", "qr-reader-license"),
                            {"source": "npm", "package": "qr", "version": "0.7.3", "license": "(MIT OR Apache-2.0)",
                             "tarball_integrity": "sha512-+qegIu09374TZnkVJL2ABO2j+vxTVC5Kdf0pb8OP27nAIckRaewMEvNKnMCZJlYmf5Tphs7hEThfwZQ6MMvPmQ=="}),
            **dict.fromkeys(("qr-zlib", "qr-zlib-license"),
                            {"source": "npm", "package": "fflate", "version": "0.8.3", "license": "MIT",
                             "tarball_integrity": "sha512-tbZNuJrLwGUp3zshBtdy4W+ORxZuIh8a5ilyIEQDC5rY1f3U20JMry0Ll3WBzU58EZKsEuJFXhb5gwv8CsPvgA=="})},
        "files": {"qr": ("dist/qrcode.mjs", "assets/qr/qrcode.mjs"), "qr-license": ("LICENSE", "assets/qr/LICENSE"),
                  "qr-reader": ("decode.js", "assets/qr/reader/decode.js"),
                  "qr-reader-core": ("index.js", "assets/qr/reader/index.js"),
                  "qr-reader-license": ("LICENSE-MIT", "assets/qr/reader/LICENSE-MIT"),
                  "qr-zlib": ("esm/browser.js", "assets/qr/fflate.mjs"),
                  "qr-zlib-license": ("LICENSE", "assets/qr/fflate.LICENSE.txt")},
        "git_blobs": {"qr": "444522524987df3a4e37c2a5150dc5c8a052bd44", "qr-license": "150770c0fc2994865ccdbef6662735cc083e780d",
                      "qr-reader": "ee9ab3a035a485b60fa38010ab6e69c386cf4c05",
                      "qr-reader-core": "4698963287c51e4b536f3464edb7124032582d18",
                      "qr-reader-license": "94b40aed3cbc47685e128148b0a173a9147163ee",
                      "qr-zlib": "82af0fdb655f00655d2da3354c4533744edcde6e",
                      "qr-zlib-license": "bd36874f34b9ae537f2bbc383fdf6e320dfafe98"},
        "notices": ("qr-reader-license", "qr-zlib-license"),
        "output": "qr.mjs", "exports": ("qrMatrix", "readQR", "locateQR", "zlibSync", "unzlibSync"),
        "entry": """
import {qrcode} from './assets/qr/qrcode.mjs';
import {decodeQR} from './assets/qr/reader/decode.js';
export {zlibSync, unzlibSync} from './assets/qr/fflate.mjs';
/** [[text, "Byte" | "Numeric" | "Alphanumeric"], …] as one QR code (level L, the smallest version that holds it): its modules, a string
 * of 0 and 1 a row, 1 dark. null: no version holds it. Drawing them is DRAgoWing's (qr_svg, and QR_SVG_JS for a page). */
export function qrMatrix(segments) {
    const code = qrcode(0, 'L');
    for (const [text, mode] of segments) code.addData(text, mode);
    try { code.make(); } catch (error) {
        if (/overflow/.test(String(error?.message ?? error))) return null;
        throw error;
    }
    const at = [...Array(code.getModuleCount()).keys()];
    return at.map(row => at.map(column => code.isDark(row, column) ? 1 : 0).join(''));
}
/** The text of the QR code in an ImageData (a camera frame, a photo); null when none is read. */
export function readQR({data, width, height}) {
    try { return decodeQR({data, width, height}); } catch { return null; }
}
/** One explicitly paired local marker, not an arbitrary data QR. Only its normalized center leaves this reader. */
export function locateQR({data, width, height}, expected) {
    if (typeof expected !== 'string' || !/^local-marker:[0-9a-f]{32}$/.test(expected)) return null;
    try {
        let points;
        const decoded = decodeQR({data, width, height}, {
            pointsOnDetect: (p, value) => { if (value === expected) points = p.bounds; },
        });
        if (decoded !== expected || !Array.isArray(points) || points.length !== 4 ||
            !points.every(p => Number.isFinite(p.x) && Number.isFinite(p.y) &&
                p.x >= 0 && p.x <= width && p.y >= 0 && p.y <= height)) return null;
        return {x: points.reduce((n, p) => n + p.x, 0) / (4 * width),
                y: points.reduce((n, p) => n + p.y, 0) / (4 * height)};
    } catch { return null; }
}
""",
    },
    "cinetic": {
        "origin": {"source": None, "repository": "Leonxlnx/cinetic", "license": "MIT",
                   "ref": "ba59853731b5c1a8053fcdc979120f62921ce040"},
        "files": {"cinetic": ("skills/cinetic/kit/src/kit/motion.ts", "assets/cinetic/motion.ts"),
                  "cinetic-license": ("LICENSE", "assets/cinetic/LICENSE")},
        "git_blobs": {"cinetic": "a20619d89d8b325caa14f89c4bd1c770ec39db0b",
                      "cinetic-license": "48a2f6640b81ff8eca9ce7f6a96337692713ef5b"},
        "output": "cinetic.mjs", "exports": _CINETIC_EXPORTS, "entry": _cinetic_entry,
    },
    "canvas-confetti": {
        "origin": {"source": None, "repository": "catdad/canvas-confetti", "license": "ISC",
                   "ref": "20eebad51dde793070c373d594099a7ed8d96e22"},
        "files": {"canvas-confetti": ("src/confetti.js", "assets/canvas-confetti/confetti.js"),
                  "canvas-confetti-license": ("LICENSE", "assets/canvas-confetti/LICENSE")},
        "git_blobs": {"canvas-confetti": "3eec864ebf6d07511b062d77cc3047c2108c6ee2",
                      "canvas-confetti-license": "d703e2ecc9af0d5919992e4326d7f85ca8e7c95f"},
        "output": "canvas-confetti.mjs", "exports": ("default", "create", "shapeFromPath", "shapeFromText"),
        "entry": "import confetti from './assets/canvas-confetti/confetti.js'; export default confetti; export const {create, shapeFromPath, shapeFromText} = confetti;",
    },
    # Release v4.1.1 has its own MIT notice; do not substitute current main's CSS or license.
    "animate-css": {
        "origin": {"source": None, "repository": "animate-css/animate.css", "license": "MIT",
                   "ref": "4aa415199dd4ed7d877d10343e745e8bbb4b7a0c"},
        "files": {"animate-css": ("animate.min.css", "assets/animate-css/animate.min.css"),
                  "animate-css-license": ("LICENSE", "assets/animate-css/LICENSE")},
        "git_blobs": {"animate-css": "76d2fe1a889fe3bcaff976b5d69ba38a74712c37",
                      "animate-css-license": "22f426c97c201dd4d171f257d3ca58139323faba"},
        "output": "animate-css.mjs", "exports": ("default",), "entry": _animate_css_entry,
    },
    "curtainsjs": {
        "origin": {"source": None, "repository": "martinlaxenaire/curtainsjs", "license": "MIT",
                   "ref": "840acaf7d960931350a4e9334b78161aa9b471b7"},
        "files": {"curtainsjs": ("dist/curtains.umd.js", "assets/curtainsjs/curtains.umd.js"),
                  "curtainsjs-license": ("LICENSE.txt", "assets/curtainsjs/LICENSE.txt")},
        "git_blobs": {"curtainsjs": "e2718ce64d6f8a4407c6c41b8a119b371c5ffd49",
                      "curtainsjs-license": "0b49604f4b4058f74c5b3239c3b0c380748a53e8"},
        "output": "curtainsjs.mjs", "exports": ("Curtains", "Plane", "Vec2", "Vec3", "ShaderPass", "RenderTarget"),
        "entry": "export {Curtains, Plane, Vec2, Vec3, ShaderPass, RenderTarget} from './assets/curtainsjs/curtains.umd.js';",
    },
    "auto-animate": {
        "origin": {"source": None, "repository": "formkit/auto-animate", "license": "MIT",
                   "ref": "cdaef5660220f562770f84fec6733a13b97438e8"},
        "files": {"auto-animate": ("src/index.ts", "assets/auto-animate/index.ts"),
                  "auto-animate-license": ("LICENSE", "assets/auto-animate/LICENSE")},
        "git_blobs": {"auto-animate": "31b925a7f2300de6da5c1d4bbcf0b9c2ba1f03c5",
                      "auto-animate-license": "4e9fc4c33ae2e07c9acb89b8c44708168daf0161"},
        "output": "auto-animate.mjs", "exports": ("default", "autoAnimate", "getTransitionSizes", "vAutoAnimate"),
        "entry": "export {default, autoAnimate, getTransitionSizes, vAutoAnimate} from './assets/auto-animate/index.ts';",
    },
    # Media studios: local, opt-in browser distributions; no codec plugins,
    # installed dependencies, samples, model weights or external execution.
    "mediabunny": {
        "origin": {"source": "npm", "package": "mediabunny", "version": "1.65.2",
                   "license": "MPL-2.0",
                   "tarball_integrity": "sha512-goZpibvo/5hkc/56WVNm93Ini+o7K4y8aXA20c/BN1B+m3L5aHQa8MTvO+S1APg/YI8kMILtrX6QCqUtxLW7bA=="},
        "files": {"mediabunny": ("dist/bundles/mediabunny.min.mjs", "assets/mediabunny/mediabunny.min.mjs"),
                  "mediabunny-license": ("LICENSE", "assets/mediabunny/LICENSE")},
        "output": "mediabunny.mjs", "native": True,
    },
    # Browser image read, crop, resize and JPEG/PNG write. The official browser ESM is already bundled.
    "jimp": {
        "origin": {"source": "npm", "package": "jimp", "version": "2.3.1", "license": "MIT",
                   "tarball_integrity": "sha512-lotAI0I/r2rJUt+t9mKp2AQzGDL3CCTPOd5CFDt93/6B663AUjH1n7VSOQM+zPUjQfH4RUZWLhZg/7m6TTbPpQ=="},
        "files": {"jimp": ("dist/browser/index.js", "assets/jimp/index.js"),
                  "jimp-license": ("LICENSE", "assets/jimp/LICENSE")},
        "output": "jimp.mjs", "native": True,
    },
    "tone-midi": {
        "origin": {"source": "npm", "package": "@tonejs/midi", "version": "2.0.28", "license": "MIT",
                   "tarball_integrity": "sha512-RII6YpInPsOZ5t3Si/20QKpNqB1lZ2OCFJSOzJxz38YdY/3zqDr3uaml4JuCWkdixuPqP1/TBnXzhQ39csyoVg=="},
        "files": {"tone-midi": ("build/Midi.js", "assets/tone-midi/Midi.js"),
                  "tone-midi-license": ("LICENSE.md", "assets/tone-midi/LICENSE.md")},
        "output": "tone-midi.mjs", "exports": ("Midi",),
        "entry": "export {Midi} from './assets/tone-midi/Midi.js';\n",
    },
    "osmd": {
        "origin": {"source": "npm", "package": "opensheetmusicdisplay", "version": "2.3.1", "license": "BSD-3-Clause",
                   "tarball_integrity": "sha512-0mvP1KzFFi3/oYdOmsHqGbvFRxWiThkC9TAeGJPFWPHxD4HbfPXXqoDy+jCQr/dBNGnFKxeYeYwD3Cipgyz+Sg=="},
        "files": {"osmd": ("build/opensheetmusicdisplay.min.js", "assets/osmd/opensheetmusicdisplay.min.js"),
                  "osmd-license": ("LICENSE", "assets/osmd/LICENSE")},
        "output": "osmd.mjs", "exports": ("OpenSheetMusicDisplay",),
        "entry": "export {OpenSheetMusicDisplay} from './assets/osmd/opensheetmusicdisplay.min.js';\n",
    },
    "qoi": {
        "origin": {"source": None, "repository": "kchapelier/qoijs", "license": "MIT",
                   "ref": "1796db56e18bfe6787b92f0b696bc0aa9e9b4566"},
        "files": {"qoi": ("src/encode.js", "assets/qoi/encode.js"),
                  "qoi-license": ("LICENSE", "assets/qoi/LICENSE")},
        "git_blobs": {"qoi": "e20ce127c33d4d45ba5ac92721881768f0e76191",
                      "qoi-license": "bb640e8aaa6e295d6156cb5afa4b03c4aa82b4b1"},
        "output": "qoi.mjs", "exports": ("encodeQoiRgba",),
        "entry": """
import encode from './assets/qoi/encode.js';
export function encodeQoiRgba(data, width, height, colorspace = 0) {
    if (!Number.isSafeInteger(width) || !Number.isSafeInteger(height) ||
        width < 1 || height < 1 || width * height > 16777216) {
        throw new RangeError('QOI requires positive integer dimensions and at most 16777216 pixels');
    }
    if (!(data instanceof Uint8Array || data instanceof Uint8ClampedArray) ||
        data.length !== width * height * 4) {
        throw new TypeError('QOI requires exactly four bytes per pixel');
    }
    if (colorspace !== 0 && colorspace !== 1) {
        throw new RangeError('QOI colorspace must be 0 or 1');
    }
    const bytes = new Uint8Array(data.buffer, data.byteOffset, data.byteLength);
    return new Uint8Array(encode(bytes, {width, height, channels: 4, colorspace}));
}
""",
    },
    "gifenc": {
        "origin": {"source": None, "repository": "mattdesl/gifenc", "license": "MIT",
                   "ref": "15e2c3e65ed03c977b42fec48de59b05ee9b9f54"},
        "files": {"gifenc": ("dist/gifenc.esm.js", "assets/gifenc/gifenc.esm.js"),
                   "gifenc-license": ("LICENSE.md", "assets/gifenc/LICENSE.md")},
        "git_blobs": {"gifenc": "355398b71912ee5b88ea663d4ae567b89ccefcac",
                     "gifenc-license": "a8eef15abe12c7b14f8a6e940f1a3e8bba1c4091"},
        "output": "gifenc.mjs", "native": True,
    },
    # 🔊 crunch-code's one standalone audio ESM: procedural (no samples), pinned unchanged. Its Sfx core
    # (web/js/audio.js imports the game's swarm/music couplings) is PSWB sfx.js, not a recipe here.
    "crunch-glass": {
        "origin": {"source": None, "repository": "balaena01/crunch-code", "license": "MIT",
                   "ref": "ace2f05c45c03162a3ccb73d67b9f8a412a8be68"},
        "files": {"crunch-glass": ("web/js/ultimate/glass-sound.js", "assets/crunch-glass/glass-sound.js"),
                  "crunch-glass-license": ("LICENSE", "assets/crunch-glass/LICENSE")},
        "git_blobs": {"crunch-glass": "ccce49888f3a95672c470e3fde0840d70a758e2d",
                      "crunch-glass-license": "0ae09f5706b77535320830609c78494bf96f783c"},
        "output": "crunch-glass.mjs", "native": True,
    },
    # 🌾 Japanese text to speech: kome-tts's edition with its own readings, one folder of unchanged upstream files (the
    # module finds its engine, reading model and voice beside itself). Voice "mio" only, in upstream's three sizes. Not
    # here: its MP3 encoder (web/lamejs, LGPL), the other engines' voices (native/) and its command line, all unneeded.
    "kome-tts": {
        "runtime_assets": "WASM engine, reading model and voices in the same folder",
        "origin": {"source": None, "repository": "satoru-net/kome-tts", "license": "Apache-2.0",
                   "ref": "a8caeb48177f0e72d567442a244254446580785a"},
        "files": {"kome-tts": ("standalone/index.js", "assets/kome-tts/index.js"),
                  "kome-tts-package": ("standalone/package.json", "assets/kome-tts/package.json"),
                  "kome-tts-yomi": ("standalone/mame-yomi.js", "assets/kome-tts/mame-yomi.js"),
                  "kome-tts-matmul": ("standalone/matmul.js", "assets/kome-tts/matmul.js"),
                  "kome-tts-wasm": ("standalone/kome.wasm", "assets/kome-tts/kome.wasm"),
                  "kome-tts-yomi-model": ("standalone/mame-yomi.lzma", "assets/kome-tts/mame-yomi.lzma"),
                  "kome-tts-words": ("standalone/words.lzma", "assets/kome-tts/words.lzma"),
                  "kome-tts-voice-min": ("standalone/voice-16kb.lzma", "assets/kome-tts/voice-16kb.lzma"),
                  "kome-tts-voice-30k": ("voice/micro/voice-30kb.lzma", "assets/kome-tts/voice-30kb.lzma"),
                  "kome-tts-voice-full": ("ios/App/Data/voice.lzma", "assets/kome-tts/voice.lzma"),
                  "kome-tts-license": ("LICENSE", "assets/kome-tts/LICENSE"),
                  "kome-tts-notice": ("NOTICE", "assets/kome-tts/NOTICE"),
                  "kome-tts-ipadic": ("standalone/LICENSE-ipadic.txt", "assets/kome-tts/LICENSE-ipadic.txt")},
        "notices": ("kome-tts-notice", "kome-tts-ipadic"),
        "git_blobs": {"kome-tts": "e9c9f625d451a9538fc550718349b46dd6f2ff16",
                      "kome-tts-package": "3d623b81dab5140d0172eb2af202c619144bcce3",
                      "kome-tts-yomi": "0761beb5c6d76c1b87fd204bb2f2c1ac53033bec",
                      "kome-tts-matmul": "826a665fbf30bf7fe61e80f2dd9d1820a1a2cfd6",
                      "kome-tts-wasm": "1a73162691ee9501d6c22f3d884a07369833a405",
                      "kome-tts-yomi-model": "2c119e5f90edd48e42fd1855e544a0535a16c0e6",
                      "kome-tts-words": "41f4883a81a38363419fb97d61b1d2d83cfb5e86",
                      "kome-tts-voice-min": "043de9f7efdd82266d82f9d33da36df872c5fd08",
                      "kome-tts-voice-30k": "b6dca9d5ff06c683d2035d03b1d1f317baef38a8",
                      "kome-tts-voice-full": "5400d8682606616161396f896f15c2b70810ff44",
                      "kome-tts-license": "fab50a2d6aa844bab4a365d8e9540b9d5c09ab91",
                      "kome-tts-notice": "23513870b555be8abd89324dfb404709682d0367",
                      "kome-tts-ipadic": "40d27d328773e9db27cf5215d6e36b40c5b8f87d"},
        "output": "kome-tts", "folder": True,
    },
    # 🫘 mame-tts, kome-tts's origin: Japanese and English by phoneme, so a pronunciation in the manuscript is said with English
    # sounds. Upstream's own layout (src/ asks for ../models/), unchanged; its command line, demo and training code are left out.
    "mame-tts": {
        "runtime_assets": "reading, English and voice models in the same folder",
        "origin": {"source": None, "repository": "shunmoridev/mame-tts", "license": "Apache-2.0",
                   "ref": "f44c29d238e4d8ee122990a276c34e3d9fbbbfb8"},
        "files": {"mame-tts": ("src/index.js", "assets/mame-tts/src/index.js"),
                  "mame-tts-package": ("package.json", "assets/mame-tts/package.json"),
                  "mame-tts-yomi": ("src/mame-yomi.js", "assets/mame-tts/src/mame-yomi.js"),
                  "mame-tts-voice": ("src/chibi-tts-looped-cnn.js", "assets/mame-tts/src/chibi-tts-looped-cnn.js"),
                  "mame-tts-english": ("src/english.js", "assets/mame-tts/src/english.js"),
                  "mame-tts-matmul": ("src/matmul.js", "assets/mame-tts/src/matmul.js"),
                  "mame-tts-yomi-model": ("models/mame-yomi.bin", "assets/mame-tts/models/mame-yomi.bin"),
                  "mame-tts-voice-model": ("models/chibi-tts-looped-cnn.bin", "assets/mame-tts/models/chibi-tts-looped-cnn.bin"),
                  "mame-tts-english-model": ("models/english.bin", "assets/mame-tts/models/english.bin"),
                  "mame-tts-license": ("LICENSE", "assets/mame-tts/LICENSE"),
                  "mame-tts-notice": ("NOTICE", "assets/mame-tts/NOTICE"),
                  "mame-tts-chibi": ("LICENSES/chibi-tts.txt", "assets/mame-tts/LICENSES/chibi-tts.txt"),
                  "mame-tts-cmudict": ("LICENSES/cmudict.txt", "assets/mame-tts/LICENSES/cmudict.txt"),
                  "mame-tts-ipadic": ("LICENSES/ipadic.txt", "assets/mame-tts/LICENSES/ipadic.txt")},
        "notices": ("mame-tts-notice", "mame-tts-cmudict", "mame-tts-ipadic"),
        "git_blobs": {"mame-tts": "f948c5049ccdffc70dac7297360542331c49dccf",
                      "mame-tts-package": "1a0a997f2ced1c301725c7bc05f0d9781dbcf6b4",
                      "mame-tts-yomi": "0761beb5c6d76c1b87fd204bb2f2c1ac53033bec",
                      "mame-tts-voice": "8bcb15c35efab1c1b826974fe190ab1f08b49012",
                      "mame-tts-english": "735fb801b656934a9f3b8855a844192c9b935adb",
                      "mame-tts-matmul": "826a665fbf30bf7fe61e80f2dd9d1820a1a2cfd6",
                      "mame-tts-yomi-model": "48339e23aa2e1f5d916f20fab574ff37c82573fd",
                      "mame-tts-voice-model": "9843ba011f052750618bce1035772f2b23bfa756",
                      "mame-tts-english-model": "c12ef4f35f133624b6d659b6e4cbda8e3f3b51f5",
                      "mame-tts-license": "d645695673349e3947e8e5ae42332d0ac3164cd7",
                      "mame-tts-notice": "bea4fcfa14ef7489d839cf0ea35adaf0f7a5c664",
                      "mame-tts-chibi": "fab50a2d6aa844bab4a365d8e9540b9d5c09ab91",
                      "mame-tts-cmudict": "81a0ae8ec00962d2ccce9f93c1dcb17d3cb57abb",
                      "mame-tts-ipadic": "40d27d328773e9db27cf5215d6e36b40c5b8f87d"},
        "output": "mame-tts", "folder": True,
    },
    # CPU garment contours. The upstream file is a classic script; the entry only adds exports.
    "threadfit-patterns": {
        "origin": {"source": None, "repository": "ycwdjb599-hub/ThreadFit", "license": "MIT",
                   "ref": "86bfe66fdc68c14f5b1c242f3240ece11d40c523"},
        "files": {"threadfit-patterns": ("ThreadFit/cut/Patterns.js", "assets/threadfit-patterns/Patterns.js"),
                  "threadfit-patterns-license": ("LICENSE", "assets/threadfit-patterns/LICENSE")},
        "git_blobs": {"threadfit-patterns": "4945269629df664898ce6dcb2feaa00a238243fd",
                      "threadfit-patterns-license": "8f6f761d407e76ba73304f15b3b51b0f0336360d"},
        "output": "threadfit-patterns.mjs", "exports": ("patternSet", "reflections"),
    },
    # Pinned Cut.wasm is the cloth cutter and solver. The entry instantiates that module; it does not resimulate it.
    "threadfit-cut": {
        "origin": {"source": None, "repository": "ycwdjb599-hub/ThreadFit", "license": "MIT",
                   "ref": "86bfe66fdc68c14f5b1c242f3240ece11d40c523"},
        "files": {"threadfit-cut": ("ThreadFit/cut/Cut.wasm", "assets/threadfit-cut/Cut.wasm"),
                  "threadfit-cut-license": ("LICENSE", "assets/threadfit-cut/LICENSE")},
        "git_blobs": {"threadfit-cut": "c9ebbcecb56fdad96f351e4672c8d38ef8e6b0aa",
                      "threadfit-cut-license": "8f6f761d407e76ba73304f15b3b51b0f0336360d"},
        "output": "threadfit-cut.mjs", "exports": ("openCut",),
    },
    "humanoit-mesh": {
        "origin": {"source": None, "repository": "azakhary/humanoit", "license": "MIT",
                   "ref": "46c4ab2ffd7d3ec9fb8859bbae155c776b5c1bde"},
        "files": {"humanoit-mesh": ("src/math/mesh.js", "assets/humanoit-mesh/mesh.js"),
                  "humanoit-mesh-license": ("LICENSE", "assets/humanoit-mesh/LICENSE")},
        "git_blobs": {"humanoit-mesh": "ac4aa96ae90f6c97d30d9682424a746a2f3569e0",
                      "humanoit-mesh-license": "355e8f35f3bc994845e7bc780510f2d56184793d"},
        "output": "humanoit-mesh.mjs", "native": True,
    },
    "press-codecs": {
        "origin": {"source": None, "repository": "saturndec/press-it-all", "license": "MIT",
                   "ref": "0222730d7a5d45782456402f1bf8065ee546bfa5"},
        "files": {"press-codecs": ("orbit/src/codecs.js", "assets/press-codecs/codecs.js"),
                  "press-codecs-license": ("LICENSE", "assets/press-codecs/LICENSE")},
        "git_blobs": {"press-codecs": "5b7dbca2caddef405f8c5253a964fc9eb3f62a8a",
                      "press-codecs-license": "f45f5ad538487bb064836fb2cf4b203b42ac27f5"},
        "output": "press-codecs.mjs", "native": True,
    },
    # GNM's browser depiction. Mitsuba and pyrender stay upstream. The caller
    # supplies Three.js r134, OrbitControls, and GNM_DATA; those bytes are not in git.
    "gnm-sec5": {
        "origin": {"source": None, "repository": "google/GNM", "license": "Apache-2.0",
                   "ref": "90ba15b0d4ab97c32414a363463f66e8e9215b18"},
        "files": {"gnm-sec5": ("docs/head/assets/sec5_widget.js", "assets/gnm-sec5/sec5_widget.js"),
                  "gnm-sec5-license": ("LICENSE", "assets/gnm-sec5/LICENSE")},
        "git_blobs": {"gnm-sec5": "5831a530185a191775546d915c613202daaac72f",
                      "gnm-sec5-license": "4a7b3523e1405d867e2fc65e3d58c3346b565236"},
        "output": "gnm-sec5.mjs",
        "exports": ("GNMSolver", "eulerYXZToAxisAngle", "mount", "unpackModelData"),
    },
    "gnm-sec3": {
        "origin": {"source": None, "repository": "google/GNM", "license": "Apache-2.0",
                   "ref": "90ba15b0d4ab97c32414a363463f66e8e9215b18"},
        "files": {"gnm-sec3": ("docs/head/assets/sec3_widget.js", "assets/gnm-sec3/sec3_widget.js"),
                  "gnm-sec3-license": ("LICENSE", "assets/gnm-sec3/LICENSE")},
        "git_blobs": {"gnm-sec3": "0c8b0331488e304d1a3afcf0852849b845931a88",
                      "gnm-sec3-license": "4a7b3523e1405d867e2fc65e3d58c3346b565236"},
        "output": "gnm-sec3.mjs",
        "exports": ("PARTS_SPEC", "mount"),
    },
    # Sculta's original GPL source is a standalone browser/Worker module.
    # The matching WASM is acquired separately by an explicit caller or test;
    # never publish either asset in MAKIMONO's CI artifacts.
    "sculta": {
        "runtime_assets": "official matching WASM",
        "origin": {"source": None, "repository": "wrong-nebula/sculta", "license": "GPL-3.0-or-later",
                   "license_reviewed": True, "ref": "72f85d57e766fcaab7cf7d23e638c77cd653566a"},
        "files": {"sculta": ("lib/edge.mjs", "assets/sculta/edge.mjs"),
                  "sculta-license": ("LICENSE", "assets/sculta/LICENSE")},
        "git_blobs": {"sculta": "8954955b60d37eeaae7a0f0d356192aa1d051f5a",
                      "sculta-license": "f288702d2fa16d3cdf0035b15a9fcbc552cd88e7"},
        "output": "sculta.mjs", "native": True,
    },
    "recast": {
        "runtime_assets": "caller-supplied matching WASM factory",
        "origin": _RECAST_ORIGINS["core"],
        "origins": {
            "recast-generators": _RECAST_ORIGINS["generators"],
            "recast-generators-license": _RECAST_ORIGINS["generators"],
            "recast-wasm-fixture": _RECAST_ORIGINS["wasm"],
            "recast-wasm-license": _RECAST_ORIGINS["wasm"],
        },
        "files": {
            "recast": ("dist/index.mjs", "node_modules/@recast-navigation/core/index.js"),
            "recast-license": ("LICENSE", "assets/recast/core/LICENSE"),
            "recast-generators": ("dist/index.mjs", "assets/recast/generators/index.mjs"),
            "recast-generators-license": ("LICENSE", "assets/recast/generators/LICENSE"),
            "recast-wasm-fixture": ("dist/recast-navigation.wasm-compat.js", "assets/recast/wasm/recast-navigation.wasm-compat.js"),
            "recast-wasm-license": ("LICENSE", "assets/recast/wasm/LICENSE"),
        },
        "notices": ("recast-generators-license",),
        "output": "recast.mjs",
        "exports": ("init", "NavMeshQuery", "Crowd", "exportNavMesh", "importNavMesh",
                    "generateSoloNavMesh", "generateTiledNavMesh", "generateTileCache"),
        "absent": {"@recast-navigation/wasm":
                   "export default async function () { throw new Error('Recast requires a caller-supplied WASM factory'); }"},
        "entry": """export {init, NavMeshQuery, Crowd, exportNavMesh, importNavMesh} from '@recast-navigation/core';
export {generateSoloNavMesh, generateTiledNavMesh, generateTileCache} from './assets/recast/generators/index.mjs';
""",
    },
    # Official browser/WASM 3D rigid-body physics; compat build inlines WASM (no separate factory).
    "rapier": {
        "origin": {"source": "npm", "package": "@dimforge/rapier3d-compat", "version": "0.21.0",
                   "license": "Apache-2.0",
                   "tarball_integrity": "sha512-tCl1HPGwOhn5aCQbgqWbOH+Nx/5fnr3IPAnzQuR7zIhC/raqi2yxC6LhvZqjdI2El5hQgY5RDAwDrAjAi2FdPA=="},
        "files": {"rapier": ("dist/rapier.mjs", "assets/rapier.mjs"),
                  "rapier-license": ("LICENSE", "assets/rapier.LICENSE.txt")},
        "git_blobs": {"rapier": "d5f311bcc987cd451b6e8ced77532a2fb0166ef7",
                      "rapier-license": "e579674df63f86fde1903c3295a7125d15d83826"},
        "output": "rapier.mjs", "native": True,
    },
    # The Rust CLI consumes JSON jobs. Only its pinned input vocabulary enters this local ESM.
    "archify": {
        "external_execution": "Archify CLI validates and renders diagrams. ESM exposes input schemas only.",
        "origin": {"source": None, "repository": "tt-a1i/archify", "license": "Apache-2.0",
                   "ref": "694919b8b402137380e97b4f65f0f9ae244cf622"},
        "files": {
            "archify": ("archify/schemas/common.schema.json", "assets/archify/common.schema.json"),
            "archify-architecture": ("archify/schemas/architecture.schema.json", "assets/archify/architecture.schema.json"),
            "archify-workflow": ("archify/schemas/workflow.schema.json", "assets/archify/workflow.schema.json"),
            "archify-sequence": ("archify/schemas/sequence.schema.json", "assets/archify/sequence.schema.json"),
            "archify-dataflow": ("archify/schemas/dataflow.schema.json", "assets/archify/dataflow.schema.json"),
            "archify-lifecycle": ("archify/schemas/lifecycle.schema.json", "assets/archify/lifecycle.schema.json"),
            "archify-erd": ("archify/schemas/erd.schema.json", "assets/archify/erd.schema.json"),
            "archify-class": ("archify/schemas/class.schema.json", "assets/archify/class.schema.json"),
            "archify-tree": ("archify/schemas/tree.schema.json", "assets/archify/tree.schema.json"),
            "archify-timeline": ("archify/schemas/timeline.schema.json", "assets/archify/timeline.schema.json"),
            "archify-waterfall": ("archify/schemas/waterfall.schema.json", "assets/archify/waterfall.schema.json"),
            "archify-license": ("LICENSE", "assets/archify/LICENSE"),
            "archify-notice": ("NOTICE", "assets/archify/NOTICE"),
        },
        "git_blobs": {
            "archify": "ffed61d548882c0593fec4de5924daa13788ca5c",
            "archify-architecture": "9181e4343fe7f0779a58c7a877570eea0b329ae1",
            "archify-workflow": "1ba2293295de909b2d7547ce793d21a61f445033",
            "archify-sequence": "571ca727c4aaea8791a32048d67bd1d72e2dec20",
            "archify-dataflow": "7a1afb28355ee099bbbcb2ca8365b0ebd0b7ff98",
            "archify-lifecycle": "1ca7fe6875f310df6d98b953c97605c1c7f413a8",
            "archify-erd": "f1ce2a4aa4db385ec0fd1f65268ac5798fc56180",
            "archify-class": "370a682000d5a7c02b42bedc4a02ba98be814dad",
            "archify-tree": "99a4907dd6e8c40810d4be304320ee330fd20d58",
            "archify-timeline": "d46ac8ebbb6abb7f22dcc09f89bb69272af76444",
            "archify-waterfall": "7e3a794ccb2eea70a5e3e15b8423a133ba6c3654",
            "archify-license": "d645695673349e3947e8e5ae42332d0ac3164cd7",
            "archify-notice": "c9e0c0446c91b02c49e2b9c5479878ae24b0a052",
        },
        "notices": ("archify-notice",),
        "output": "archify.mjs",
        "exports": ("schemas",),
        "entry": _archify_entry,
    },
    "formframe": {
        "external_execution": "FormFrame CLI; ESM only prepares jobs",
        "origin": {"source": None, "repository": "sungkue/FormFrame",
                   "ref": "79a8b1108d0880d8cb296d3855a23aa9a25502d5",
                   "license": "AGPL-3.0-or-later", "license_reviewed": True},
        "files": {"formframe": ("job.schema.json", "assets/formframe/job.schema.json"),
                  "formframe-license": ("LICENSE", "assets/formframe/LICENSE")},
        "git_blobs": {"formframe": "8109f11d130b19b909a3c3bc934f53c7c551f6df",
                      "formframe-license": "be3f7b28e564e7dd05eaf59d64adba1a4065ac0e"},
        "output": "formframe.mjs",
        "exports": ("operations", "jobJSON"),
        "entry": _formframe_entry,
    },
    # Design modules are opt-in. Native files retain upstream bytes; the closed
    # Three.js and Motion bundles reuse the existing esbuild, not a new resolver.
    "three": {
        "origin": {"source": None, "repository": "mrdoob/three.js", "license": "MIT",
                   "ref": "ef8cc6431ec0caea30aa9326dcf5d55d83f77391"},
        "files": {"three": ("build/three.module.js", "assets/three/three.module.js"),
                  "three-core": ("build/three.core.js", "assets/three/three.core.js"),
                  "three-license": ("LICENSE", "assets/three/LICENSE")},
        "git_blobs": {"three": "7d4937d72b2db021752f11579e904d98704e1fc4",
                      "three-core": "0fe012844df2f5f3a93dd95fbf7be9f8b550a991",
                      "three-license": "8ada2a5f982916b0ba4b7a0aa7de347587e745d7"},
        "output": "three.mjs",
        "exports": tuple((
            "AdditiveAnimationBlendMode AlwaysStencilFunc AmbientLight AnimationAction AnimationClip "
            "AnimationLoader AnimationMixer AnimationObjectGroup AnimationUtils ArcCurve ArrowHelper "
            "AttachedBindMode Audio AudioAnalyser AudioContext AudioListener AudioLoader AxesHelper "
            "BasicDepthPacking BasicShadowMap BatchedMesh BezierInterpolant Bone BooleanKeyframeTrack Box2 Box3 "
            "Box3Helper BoxHelper BufferGeometryLoader Cache Camera CameraHelper CanvasTexture CapsuleGeometry "
            "CatmullRomCurve3 CircleGeometry Clock ColorKeyframeTrack Compatibility CompressedArrayTexture "
            "CompressedCubeTexture CompressedTexture CompressedTextureLoader ConeGeometry Controls "
            "CubeTextureLoader CubicBezierCurve CubicBezierCurve3 CubicInterpolant CullFaceFrontBack Curve "
            "CurvePath CylinderGeometry Cylindrical DataTextureLoader DataUtils DecrementStencilOp "
            "DecrementWrapStencilOp DefaultLoadingManager DetachedBindMode DirectionalLight DirectionalLightHelper "
            "DiscreteInterpolant DodecahedronGeometry DynamicCopyUsage DynamicDrawUsage DynamicReadUsage "
            "EdgesGeometry EllipseCurve EqualStencilFunc Euler ExtrudeGeometry FileLoader Float16BufferAttribute "
            "Fog FogExp2 FramebufferTexture GLBufferAttribute GLSL1 GreaterEqualStencilFunc GreaterStencilFunc "
            "GridHelper Group HTMLTexture HemisphereLight HemisphereLightHelper IcosahedronGeometry "
            "ImageBitmapLoader ImageLoader ImageUtils IncrementStencilOp IncrementWrapStencilOp "
            "InstancedBufferAttribute InstancedBufferGeometry InstancedInterleavedBuffer InstancedMesh "
            "Int16BufferAttribute Int32BufferAttribute Int8BufferAttribute InterleavedBuffer "
            "InterleavedBufferAttribute Interpolant InterpolateBezier InterpolateDiscrete InterpolateLinear "
            "InterpolateSmooth InterpolationSamplingMode InterpolationSamplingType InvertStencilOp KeepStencilOp "
            "KeyframeTrack LOD LatheGeometry LessEqualStencilFunc LessStencilFunc Light LightProbe LightShadow "
            "Line Line3 LineBasicMaterial LineCurve LineCurve3 LineDashedMaterial LineLoop LineSegments "
            "LinearInterpolant LinearMipMapLinearFilter LinearMipMapNearestFilter Loader LoaderUtils "
            "LoadingManager LoopOnce LoopPingPong LoopRepeat MOUSE Material MaterialBlending MaterialLoader "
            "MathUtils Matrix2 MeshBasicMaterial MeshLambertMaterial MeshMatcapMaterial MeshNormalMaterial "
            "MeshPhongMaterial MeshPhysicalMaterial MeshStandardMaterial MeshToonMaterial "
            "NearestMipMapLinearFilter NearestMipMapNearestFilter NeverStencilFunc NoNormalPacking "
            "NormalAnimationBlendMode NormalGAPacking NormalRGPacking NotEqualStencilFunc NumberKeyframeTrack "
            "Object3D ObjectLoader OctahedronGeometry Path PlaneHelper PointLight PointLightHelper Points "
            "PointsMaterial PolarGridHelper PolyhedronGeometry PositionalAudio PropertyBinding PropertyMixer "
            "QuadraticBezierCurve QuadraticBezierCurve3 Quaternion QuaternionKeyframeTrack "
            "QuaternionLinearInterpolant RGBADepthPacking RGBDepthPacking RGBIntegerFormat RGDepthPacking Ray "
            "Raycaster RectAreaLight RenderObjectRefreshType RenderTarget RenderTarget3D ReplaceStencilOp "
            "RingGeometry Scene ShadowMaterial Shape ShapeGeometry ShapePath ShapeUtils Skeleton SkeletonHelper "
            "SkinnedMesh Source Sphere SphereGeometry Spherical SphericalHarmonics3 SplineCurve SpotLight "
            "SpotLightHelper Sprite SpriteMaterial StaticCopyUsage StaticDrawUsage StaticReadUsage StereoCamera "
            "StreamCopyUsage StreamDrawUsage StreamReadUsage StringKeyframeTrack TOUCH TetrahedronGeometry "
            "TextureLoader TextureSource TextureUtils Timer TimestampQuery TorusGeometry TorusKnotGeometry "
            "Triangle TriangleFanDrawMode TriangleStripDrawMode TrianglesDrawMode TubeGeometry UVMapping "
            "Uint8BufferAttribute Uint8ClampedBufferAttribute Uniform UniformsGroup VectorKeyframeTrack "
            "VideoFrameTexture VideoTexture WebGL3DRenderTarget WebGLArrayRenderTarget WebGPUCoordinateSystem "
            "WireframeGeometry WrapAroundEnding ZeroCurvatureEnding ZeroSlopeEnding ZeroStencilOp "
            "getConsoleFunction setConsoleFunction ACESFilmicToneMapping AddEquation AddOperation AdditiveBlending "
            "AgXToneMapping AlphaFormat AlwaysCompare AlwaysDepth ArrayCamera BackSide BoxGeometry BufferAttribute "
            "BufferGeometry ByteType CineonToneMapping ClampToEdgeWrapping Color ColorManagement "
            "ConstantAlphaFactor ConstantColorFactor CubeCamera CubeDepthTexture CubeReflectionMapping "
            "CubeRefractionMapping CubeTexture CullFaceBack CullFaceFront CullFaceNone CustomBlending "
            "CustomToneMapping Data3DTexture DataArrayTexture DataTexture DepthFormat DepthStencilFormat "
            "DepthTexture DoubleSide DstAlphaFactor DstColorFactor EqualCompare EqualDepth "
            "EquirectangularReflectionMapping EquirectangularRefractionMapping EventDispatcher ExternalTexture "
            "Float32BufferAttribute FloatType FrontSide Frustum FrustumArray GLSL3 GreaterCompare GreaterDepth "
            "GreaterEqualCompare GreaterEqualDepth HalfFloatType IntType Layers LessCompare LessDepth "
            "LessEqualCompare LessEqualDepth LinearFilter LinearMipmapLinearFilter LinearMipmapNearestFilter "
            "LinearSRGBColorSpace LinearToneMapping LinearTransfer Matrix3 Matrix4 MaxEquation Mesh "
            "MeshDepthMaterial MeshDistanceMaterial MinEquation MirroredRepeatWrapping MixOperation "
            "MultiplyBlending MultiplyOperation NearestFilter NearestMipmapLinearFilter NearestMipmapNearestFilter "
            "NeutralToneMapping NeverCompare NeverDepth NoBlending NoColorSpace NoToneMapping NormalBlending "
            "NotEqualCompare NotEqualDepth ObjectSpaceNormalMap OneFactor OneMinusConstantAlphaFactor "
            "OneMinusConstantColorFactor OneMinusDstAlphaFactor OneMinusDstColorFactor OneMinusSrcAlphaFactor "
            "OneMinusSrcColorFactor OrthographicCamera PCFShadowMap PCFSoftShadowMap PMREMGenerator "
            "PerspectiveCamera Plane PlaneGeometry R11_EAC_Format RED_GREEN_RGTC2_Format RED_RGTC1_Format REVISION "
            "RG11_EAC_Format RGBAFormat RGBAIntegerFormat RGBA_ASTC_10x10_Format RGBA_ASTC_10x5_Format "
            "RGBA_ASTC_10x6_Format RGBA_ASTC_10x8_Format RGBA_ASTC_12x10_Format RGBA_ASTC_12x12_Format "
            "RGBA_ASTC_4x4_Format RGBA_ASTC_5x4_Format RGBA_ASTC_5x5_Format RGBA_ASTC_6x5_Format "
            "RGBA_ASTC_6x6_Format RGBA_ASTC_8x5_Format RGBA_ASTC_8x6_Format RGBA_ASTC_8x8_Format RGBA_BPTC_Format "
            "RGBA_ETC2_EAC_Format RGBA_PVRTC_2BPPV1_Format RGBA_PVRTC_4BPPV1_Format RGBA_S3TC_DXT1_Format "
            "RGBA_S3TC_DXT3_Format RGBA_S3TC_DXT5_Format RGBFormat RGB_BPTC_SIGNED_Format RGB_BPTC_UNSIGNED_Format "
            "RGB_ETC1_Format RGB_ETC2_Format RGB_PVRTC_2BPPV1_Format RGB_PVRTC_4BPPV1_Format RGB_S3TC_DXT1_Format "
            "RGFormat RGIntegerFormat RawShaderMaterial RedFormat RedIntegerFormat ReinhardToneMapping "
            "RepeatWrapping ReverseSubtractEquation SIGNED_R11_EAC_Format SIGNED_RED_GREEN_RGTC2_Format "
            "SIGNED_RED_RGTC1_Format SIGNED_RG11_EAC_Format SRGBColorSpace SRGBTransfer ShaderChunk ShaderLib "
            "ShaderMaterial ShortType SrcAlphaFactor SrcAlphaSaturateFactor SrcColorFactor SubtractEquation "
            "SubtractiveBlending TangentSpaceNormalMap Texture Uint16BufferAttribute Uint32BufferAttribute "
            "UniformsLib UniformsUtils UnsignedByteType UnsignedInt101111Type UnsignedInt248Type "
            "UnsignedInt5999Type UnsignedIntType UnsignedShort4444Type UnsignedShort5551Type UnsignedShortType "
            "VSMShadowMap Vector2 Vector3 Vector4 WebGLCoordinateSystem WebGLCubeRenderTarget WebGLRenderTarget "
            "WebGLRenderer WebGLUtils WebXRController ZeroFactor createCanvasElement error log warn warnOnce "
        ).split()),
        "entry": "export * from './assets/three/three.module.js';\n",
    },
    # Same Three.js pin as the WebGL module. WebGPURenderer falls back to WebGL2 when no adapter is present.
    "three-webgpu": {
        "origin": {"source": None, "repository": "mrdoob/three.js", "license": "MIT",
                   "ref": "ef8cc6431ec0caea30aa9326dcf5d55d83f77391"},
        "files": {"three-webgpu": ("build/three.webgpu.js", "assets/three-webgpu/three.webgpu.js"),
                  "three-webgpu-core": ("build/three.core.js", "assets/three-webgpu/three.core.js"),
                  "three-webgpu-tsl": ("build/three.tsl.js", "assets/three-webgpu/three.tsl.js"),
                  "three-webgpu-nodes": ("build/three.nodes.js", "assets/three-webgpu/three.nodes.js"),
                  "three-webgpu-license": ("LICENSE", "assets/three-webgpu/LICENSE")},
        "git_blobs": {"three-webgpu": "56cd17d29de6ab47a00c89b4fbdbfd5ff40dc561",
                      "three-webgpu-core": "0fe012844df2f5f3a93dd95fbf7be9f8b550a991",
                      "three-webgpu-tsl": "4d29928ee09492911a1baf4ad438a7d58f87c227",
                      "three-webgpu-nodes": "bcedf5d02069be1169fd6f9a6fbf01f845954ce3",
                      "three-webgpu-license": "8ada2a5f982916b0ba4b7a0aa7de347587e745d7"},
        "output": "three-webgpu.mjs",
        "exports": tuple((
            "AdditiveAnimationBlendMode AnimationAction AnimationClip AnimationLoader AnimationMixer "
            "AnimationObjectGroup AnimationUtils ArcCurve ArrowHelper AttachedBindMode Audio AudioAnalyser "
            "AudioContext AudioListener AudioLoader AxesHelper BasicDepthPacking BasicShadowMap BatchedMesh "
            "BezierInterpolant Bone BooleanKeyframeTrack Box2 Box3 Box3Helper BoxGeometry BoxHelper "
            "BufferAttribute BufferGeometry BufferGeometryLoader Cache Camera CameraHelper CanvasTexture "
            "CapsuleGeometry CatmullRomCurve3 CircleGeometry Clock ColorKeyframeTrack CompressedArrayTexture "
            "CompressedCubeTexture CompressedTexture CompressedTextureLoader ConeGeometry Controls CubeCamera "
            "CubeDepthTexture CubeTextureLoader CubicBezierCurve CubicBezierCurve3 CubicInterpolant "
            "CullFaceFrontBack Curve CurvePath CustomToneMapping Cylindrical Data3DTexture DataArrayTexture "
            "DataTextureLoader DataUtils DefaultLoadingManager DetachedBindMode DirectionalLightHelper "
            "DiscreteInterpolant DodecahedronGeometry DynamicCopyUsage DynamicReadUsage EdgesGeometry "
            "EllipseCurve Euler ExternalTexture ExtrudeGeometry Float32BufferAttribute Fog FogExp2 "
            "GLBufferAttribute GLSL1 GLSL3 GridHelper HTMLTexture HemisphereLightHelper IcosahedronGeometry "
            "ImageBitmapLoader ImageLoader ImageUtils InstancedBufferAttribute InstancedBufferGeometry "
            "InstancedInterleavedBuffer InstancedMesh Int16BufferAttribute Int32BufferAttribute "
            "Int8BufferAttribute InterleavedBuffer InterleavedBufferAttribute Interpolant InterpolateBezier "
            "InterpolateDiscrete InterpolateLinear InterpolateSmooth InterpolationSamplingMode "
            "InterpolationSamplingType KeyframeTrack LOD LatheGeometry Layers Light LightShadow Line Line3 "
            "LineCurve LineCurve3 LineLoop LineSegments LinearInterpolant LinearMipMapLinearFilter "
            "LinearMipMapNearestFilter LinearSRGBColorSpace LoaderUtils LoadingManager LoopOnce LoopPingPong "
            "LoopRepeat MOUSE MathUtils MeshDepthMaterial MeshDistanceMaterial NearestMipMapLinearFilter "
            "NearestMipMapNearestFilter NoNormalPacking NormalAnimationBlendMode NormalGAPacking "
            "NormalRGPacking NumberKeyframeTrack Object3D ObjectSpaceNormalMap OctahedronGeometry "
            "OrthographicCamera Path PlaneHelper PointLightHelper Points PolarGridHelper PolyhedronGeometry "
            "PositionalAudio PropertyBinding PropertyMixer QuadraticBezierCurve QuadraticBezierCurve3 "
            "QuaternionKeyframeTrack QuaternionLinearInterpolant RGBADepthPacking RGBDepthPacking "
            "RGDepthPacking RawShaderMaterial Ray Raycaster RenderTarget3D RingGeometry ShaderMaterial Shape "
            "ShapeGeometry ShapePath ShapeUtils Skeleton SkeletonHelper SkinnedMesh Source Sphere Spherical "
            "SphericalHarmonics3 SplineCurve SpotLightHelper Sprite StaticCopyUsage StaticDrawUsage "
            "StaticReadUsage StereoCamera StreamCopyUsage StreamDrawUsage StreamReadUsage StringKeyframeTrack "
            "TOUCH TangentSpaceNormalMap TetrahedronGeometry TextureLoader TextureSource TextureUtils Timer "
            "TorusGeometry TorusKnotGeometry Triangle TriangleFanDrawMode TriangleStripDrawMode "
            "TrianglesDrawMode TubeGeometry UVMapping Uint8BufferAttribute Uint8ClampedBufferAttribute Uniform "
            "UniformsGroup VectorKeyframeTrack VideoFrameTexture VideoTexture WebGL3DRenderTarget "
            "WebGLArrayRenderTarget WebGLRenderTarget WireframeGeometry WrapAroundEnding ZeroCurvatureEnding "
            "ZeroSlopeEnding getConsoleFunction log setConsoleFunction AONode ArrayElementNode ArrayNode "
            "AssignNode AtomicFunctionNode AttributeNode BarrierNode BitcastNode BitcountNode BlendMode "
            "BufferAttributeNode BufferNode BuiltinNode BumpMapNode BypassNode ClippingNode ColorSpaceNode "
            "ComputeBuiltinNode ComputeNode ConditionalNode ConstNode ContextNode ConvertNode CubeTextureNode "
            "DebugNode DeferredNode EventNode FlipNode FrontFacingNode FunctionCallNode FunctionOverloadingNode IndexNode "
            "InputNode InspectorNode IrradianceNode IsolateNode JoinNode LightingContextNode LoopNode MRTNode "
            "MaterialNode MaterialReferenceNode MathNode MaxMipLevelNode MemberNode ModelNode NodeError "
            "NodeMaterialObserver NodeShaderStage NodeType NodeUtils NormalMapNode Object3DNode OperatorNode "
            "OutputStructNode OverrideContextNode PMREMGenerator PMREMNode PackFloatNode Packed4x8IntegerNode "
            "PassNode PointShadowNode PointUVNode PropertyNode RTTNode RangeNode ReferenceAttributeNode "
            "ReferenceBaseNode ReferenceNode ReflectorNode RenderOutputNode "
            "RendererReferenceNode RendererUtils RotateNode SampleNode SetNode ShadowBaseNode "
            "ShadowNode SplitNode StackNode StorageBufferNode "
            "StorageInstancedBufferAttribute StorageStructNode StorageTexture3DNode StorageTextureNode StructNode StructTypeNode "
            "SubBuildNode SubgroupFunctionNode TSL Texture3DNode TextureSizeNode ToneMappingNode "
            "ToonOutlinePassNode UniformArrayNode UniformGroupNode UniformNode UnpackFloatNode UserDataNode "
            "VaryingNode VelocityNode VertexColorNode ViewportDepthNode ViewportDepthTextureNode "
            "ViewportSharedTextureNode ViewportTextureNode WorkgroupInfoNode defaultShaderStages "
            "ACESFilmicToneMapping AddEquation AddOperation AdditiveBlending AgXToneMapping AlphaFormat "
            "AlwaysCompare AlwaysDepth AlwaysStencilFunc AmbientLight AmbientLightNode AnalyticLightNode "
            "ArrayCamera BackSide Backend BasicEnvironmentNode BasicLightMapNode BasicNodeLibrary BundleGroup "
            "ByteType CanvasTarget CineonToneMapping ClampToEdgeWrapping ClippingGroup CodeNode Color "
            "ColorManagement Compatibility ConstantAlphaFactor ConstantColorFactor CubeMapNode "
            "CubeReflectionMapping CubeRefractionMapping CubeRenderTarget CubeTexture CullFaceBack "
            "CullFaceFront CullFaceNone CustomBlending CylinderGeometry DataTexture DecrementStencilOp "
            "DecrementWrapStencilOp DepthFormat DepthStencilFormat DepthTexture DirectRenderPipeline "
            "DirectionalLight DirectionalLightNode DoubleSide DstAlphaFactor DstColorFactor DynamicDrawUsage "
            "EnvironmentNode EqualCompare EqualDepth EqualStencilFunc EquirectangularReflectionMapping "
            "EquirectangularRefractionMapping EventDispatcher ExpressionNode FileLoader Float16BufferAttribute "
            "FloatType FramebufferTexture FrontSide Frustum FrustumArray FunctionNode GLSLNodeBuilder GPUTimer "
            "GLSLNodeParser GreaterCompare GreaterDepth GreaterEqualCompare GreaterEqualDepth "
            "GreaterEqualStencilFunc GreaterStencilFunc Group HalfFloatType HemisphereLight "
            "HemisphereLightNode IESSpotLight IESSpotLightNode IncrementStencilOp IncrementWrapStencilOp "
            "IndirectStorageBufferAttribute InspectorBase IntType InvertStencilOp KeepStencilOp LessCompare "
            "LessDepth LessEqualCompare LessEqualDepth LessEqualStencilFunc LessStencilFunc LightProbe "
            "LightProbeNode Lighting LightingModel LightingNode LightsNode Line2NodeMaterial LineBasicMaterial "
            "LineBasicNodeMaterial LineDashedMaterial LineDashedNodeMaterial LinearFilter "
            "LinearMipmapLinearFilter LinearMipmapNearestFilter LinearToneMapping LinearTransfer Loader "
            "Material MaterialBlending MaterialLoader Matrix2 Matrix3 Matrix4 MaxEquation Mesh "
            "MeshBasicMaterial MeshBasicNodeMaterial MeshLambertMaterial MeshLambertNodeMaterial "
            "MeshMatcapMaterial MeshMatcapNodeMaterial MeshNormalMaterial MeshNormalNodeMaterial "
            "MeshPhongMaterial MeshPhongNodeMaterial MeshPhysicalMaterial MeshPhysicalNodeMaterial "
            "MeshSSSNodeMaterial MeshStandardMaterial MeshStandardNodeMaterial MeshToonMaterial "
            "MeshToonNodeMaterial MinEquation MirroredRepeatWrapping MixOperation MultiplyBlending "
            "MultiplyOperation NearestFilter NearestMipmapLinearFilter NearestMipmapNearestFilter "
            "NeutralToneMapping NeverCompare NeverDepth NeverStencilFunc NoBlending NoColorSpace "
            "NoToneMapping Node NodeAccess NodeAttribute NodeBuilder NodeCache NodeCode NodeFrame "
            "NodeFunctionInput NodeLoader NodeMaterial NodeMaterialInstance NodeMaterialLoader "
            "NodeObjectLoader NodeUniform NodeUpdateType NodeVar NodeVarying NormalBlending NotEqualCompare "
            "NotEqualDepth NotEqualStencilFunc ObjectLoader OneFactor OneMinusConstantAlphaFactor "
            "OneMinusConstantColorFactor OneMinusDstAlphaFactor OneMinusDstColorFactor OneMinusSrcAlphaFactor "
            "OneMinusSrcColorFactor PCFShadowMap PCFSoftShadowMap ParameterNode PerspectiveCamera "
            "PhongLightingModel PhysicalLightingModel Plane PlaneGeometry PointLight PointLightNode "
            "PointsMaterial PointsNodeMaterial PostProcessing ProjectorLight ProjectorLightNode QuadMesh "
            "Quaternion R11_EAC_Format RED_GREEN_RGTC2_Format RED_RGTC1_Format REVISION RG11_EAC_Format "
            "RGBAFormat RGBAIntegerFormat RGBA_ASTC_10x10_Format RGBA_ASTC_10x5_Format RGBA_ASTC_10x6_Format "
            "RGBA_ASTC_10x8_Format RGBA_ASTC_12x10_Format RGBA_ASTC_12x12_Format RGBA_ASTC_4x4_Format "
            "RGBA_ASTC_5x4_Format RGBA_ASTC_5x5_Format RGBA_ASTC_6x5_Format RGBA_ASTC_6x6_Format "
            "RGBA_ASTC_8x5_Format RGBA_ASTC_8x6_Format RGBA_ASTC_8x8_Format RGBA_BPTC_Format "
            "RGBA_ETC2_EAC_Format RGBA_PVRTC_2BPPV1_Format RGBA_PVRTC_4BPPV1_Format RGBA_S3TC_DXT1_Format "
            "RGBA_S3TC_DXT3_Format RGBA_S3TC_DXT5_Format RGBFormat RGBIntegerFormat RGB_BPTC_SIGNED_Format "
            "RGB_BPTC_UNSIGNED_Format RGB_ETC1_Format RGB_ETC2_Format RGB_PVRTC_2BPPV1_Format "
            "RGB_PVRTC_4BPPV1_Format RGB_S3TC_DXT1_Format RGFormat RGIntegerFormat ReadbackBuffer "
            "RectAreaLight RectAreaLightNode RedFormat RedIntegerFormat ReinhardToneMapping "
            "RenderObjectRefreshType RenderPipeline RenderTarget Renderer RepeatWrapping ReplaceStencilOp "
            "ReverseSubtractEquation SIGNED_R11_EAC_Format SIGNED_RED_GREEN_RGTC2_Format "
            "SIGNED_RED_RGTC1_Format SIGNED_RG11_EAC_Format SRGBColorSpace SRGBTransfer Scene ShadowMaterial "
            "ShadowNodeMaterial ShortType SphereGeometry SpotLight SpotLightNode SpriteMaterial "
            "SpriteNodeMaterial SrcAlphaFactor SrcAlphaSaturateFactor SrcColorFactor StackTrace "
            "StandardDrawingPipeline StandardNodeLibrary Storage3DTexture StorageArrayTexture "
            "StorageBufferAttribute StorageTexture SubtractEquation SubtractiveBlending TempNode Texture "
            "TextureNode TimestampQuery Uint16BufferAttribute Uint32BufferAttribute UnsignedByteType "
            "UnsignedInt101111Type UnsignedInt248Type UnsignedInt5999Type UnsignedIntType "
            "UnsignedShort4444Type UnsignedShort5551Type UnsignedShortType VSMShadowMap VarNode Vector2 "
            "Vector3 Vector4 VolumeNodeMaterial WGSLNodeBuilder WebGLBackend WebGLCapabilities "
            "WebGLCoordinateSystem WebGPUBackend WebGPUCoordinateSystem WebGPURenderer WebXRController "
            "ZeroFactor ZeroStencilOp createCanvasElement defaultBuildStages error shaderStages "
            "vectorComponents warn warnOnce"
        ).split()),
        "entry": "export * from './assets/three-webgpu/three.webgpu.js';\n",
    },
    "anime": {
        "origin": {"source": None, "repository": "juliangarnier/anime", "license": "MIT",
                   "ref": "7335a6585502055b8ee85272822d9dafac0f4310"},
        "files": {"anime": ("dist/bundles/anime.esm.min.js", "assets/anime/anime.esm.min.js"),
                  "anime-license": ("LICENSE.md", "assets/anime/LICENSE.md")},
        "git_blobs": {"anime": "29a3cd051ba007940dff8d91b8dd4af7194b3756",
                      "anime-license": "f999fa58ebdda6d8d0f3ae581ebdfe821f09603a"},
        "output": "anime.mjs", "native": True,
    },
    # Lottie's light player deliberately excludes After Effects expressions.
    "lottie": {
        "origin": {"source": None, "repository": "airbnb/lottie-web", "license": "MIT",
                   "ref": "bede03d25d232826e0c9dca1733d542d8a7754fb"},
        "files": {"lottie": ("build/player/esm/lottie_light.min.js", "assets/lottie/lottie_light.min.js"),
                  "lottie-license": ("LICENSE.md", "assets/lottie/LICENSE.md")},
        "git_blobs": {"lottie": "1e83094a64bf70131c247cef88fa892daa63b887",
                      "lottie-license": "9c1cd7cb84357f4aa3d57ff961cd37d993055ef5"},
        "output": "lottie.mjs", "native": True,
    },
    # Archive integrities independently recorded in Open Design's pnpm-lock.yaml
    # at b7b1fc18b5e15c70f8fc50b183a04c4325bcea8b; no dependency installation.
    "roughjs": {
        "origin": {"source": "npm", "package": "roughjs", "version": "4.6.6", "license": "MIT",
                   "tarball_integrity": "sha512-ZUz/69+SYpFN/g/lUlo2FXcIjRkSu3nDarreVdGGndHEBJ6cXPdKguS8JGxwj5HA5xIbVKSmLgr5b3AWxtRfvQ=="},
        "files": {"roughjs": ("bundled/rough.esm.js", "assets/roughjs/rough.esm.js"),
                  "roughjs-license": ("LICENSE", "assets/roughjs/LICENSE")},
        "output": "roughjs.mjs", "exports": ("default",),
        "entry": "export { default } from './assets/roughjs/rough.esm.js';\n",
    },
    "motion": {
        "origin": {"source": "npm", "package": "motion", "version": "12.40.0", "license": "MIT",
                   "tarball_integrity": "sha512-yjrHUrBFW6kQvjJwRsoiPSAhC5tRwRqNGJWmiJ4CrGnbKp0V88AdzkhBmDoqIsIPfarOe0Uddd37Xq43/gIocA=="},
        "files": {"motion": ("dist/motion.js", "assets/motion/motion.js"),
                  "motion-license": ("LICENSE.md", "assets/motion/LICENSE.md")},
        "output": "motion.mjs", "exports": ("default", "animate", "scroll", "inView", "stagger"),
        "entry": """import Motion from './assets/motion/motion.js';
export default Motion;
export const {animate, scroll, inView, stagger} = Motion;
""",
    },
    # Public sampler and text encoder only. The caller supplies the runtime and model assets.
    "pixelsprite": {
        "runtime_assets": "ONNX Runtime Web, verified weights and tokenizer for inference",
        "origin": {"source": None, "repository": "umanets/pixelsprite", "license": "Apache-2.0",
                   "ref": "9be92c73597f53d85d7f6f5019266c4f0d14bd50"},
        "files": {"pixelsprite": ("docs/demo/engine.js", "assets/pixelsprite/engine.js"),
                  "pixelsprite-text": ("docs/demo/text.js", "assets/pixelsprite/text.js"),
                  "pixelsprite-license": ("LICENSE", "assets/pixelsprite/LICENSE"),
                  "pixelsprite-notice": ("NOTICE", "assets/pixelsprite/NOTICE")},
        "git_blobs": {"pixelsprite": "d633f64d8a8955768fdbc88e64cb0307832063a3",
                      "pixelsprite-text": "4a9c7c9bfc65c1c8ba89c9a37d95a40143d21a8d",
                      "pixelsprite-license": "d645695673349e3947e8e5ae42332d0ac3164cd7",
                      "pixelsprite-notice": "0e773d6734f191ee77e0b198aae2facaf4c1a12e"},
        "notices": ("pixelsprite-notice",),
        "output": "pixelsprite.mjs",
        "exports": ("HF_REPO", "modelFiles", "DATA_NAME", "halfToFloat", "loadModel", "makeRng", "guided",
                    "guidedMix", "Strategy", "edgeFlags", "pieces", "rejected", "SpriteModel",
                    "ENCODER", "encoderFiles", "loadTextEncoder"),
        "entry": """export * from './assets/pixelsprite/engine.js';
export * from './assets/pixelsprite/text.js';
""",
    },
    # asugan v0.1.0 provides palette data and the draw_rows convention. Canvas owns painting.
    "aseprite": {
        "origin": {"source": None, "repository": "asugan/aseprite-mcp-rust", "license": "MIT",
                   "ref": "03f9e7403713cfe4226aa4cdc88c1ebceb277964"},
        "files": {"aseprite": ("src/presets.json", "assets/aseprite/presets.json"),
                  "aseprite-license": ("LICENSE", "assets/aseprite/LICENSE")},
        "git_blobs": {"aseprite": "9a787f0db12195417ccca166d393011f0261e4f7",
                      "aseprite-license": "924b981a903f9fb212b3bd9ff694b8c6813c3ca3"},
        "output": "aseprite.mjs",
        "exports": ("presets", "drawRows", "drawFrame"),
        "entry": """export {default as presets} from './assets/aseprite/presets.json';

// Flat draw_rows input. Validate before painting so bad rows cannot leave a partial edit.
export function drawRows(ctx, {rows, legend, x = 0, y = 0}) {
    if (!Number.isSafeInteger(x) || !Number.isSafeInteger(y) || !Array.isArray(rows) || !rows.length ||
        !legend || typeof legend !== 'object' || Array.isArray(legend)) throw TypeError('invalid rows or legend');
    const ink = new Map();
    for (const [key, value] of Object.entries(legend)) {
        if ([...key].length !== 1) throw TypeError('invalid legend key');
        if (value == null || value === '') continue;
        if (typeof value !== 'string' || !/^#?(?:[a-f0-9]{3,4}|[a-f0-9]{6}|[a-f0-9]{8})$/i.test(value))
            throw TypeError('invalid hex colour');
        ink.set(key, value.startsWith('#') ? value : '#' + value);
    }
    let width, hasInk = false;
    for (const row of rows) {
        if (typeof row !== 'string') throw TypeError('invalid row');
        let count = 0;
        for (const key of row) {
            if (++count * rows.length > 1000000) throw RangeError('too many pixels');
            hasInk ||= ink.has(key);
        }
        width ??= count;
        if (!count || count !== width) throw RangeError('invalid row dimensions');
    }
    if (!hasInk) throw RangeError('nothing to draw');
    ctx.save();
    try {
        for (const [j, row] of rows.entries()) {
            let px = x;
            for (const key of row) {
                if (ink.has(key)) {
                    ctx.clearRect(px, y + j, 1, 1);
                    ctx.fillStyle = ink.get(key);
                    ctx.fillRect(px, y + j, 1, 1);
                }
                px++;
            }
        }
    } finally { ctx.restore(); }
}

// One Aseprite JSON frame and a decoded sheet. The host chooses the frame and timing.
export function drawFrame(ctx, sheet, {frame, rotated, trimmed, spriteSourceSize}, x = 0, y = 0, scale = 1) {
    const {x: sx, y: sy, w, h} = frame;
    const dx = trimmed ? spriteSourceSize.x : 0, dy = trimmed ? spriteSourceSize.y : 0;
    if (rotated || ![x, y, sx, sy, w, h, dx, dy, scale].every(Number.isSafeInteger) ||
        Math.min(sx, sy, dx, dy) < 0 || Math.min(w, h, scale) < 1 ||
        sx + w > (sheet.naturalWidth ?? sheet.width) || sy + h > (sheet.naturalHeight ?? sheet.height))
        throw RangeError('invalid or rotated frame');
    ctx.save();
    try {
        ctx.imageSmoothingEnabled = false;
        ctx.drawImage(sheet, sx, sy, w, h, x + dx * scale, y + dy * scale, w * scale, h * scale);
    } finally { ctx.restore(); }
}
""",
    },
    # Papercraft's independent primitives, not its agent skill, game harness,
    # audio engine or a second bundled copy of Three.js.
    "paperkit-2d": {
        "origin": {"source": None, "repository": "xikhar/papercraft", "license": "MIT",
                   "ref": "30e9aaff8aa244e2237f3ea8921952dcd2e8cda8"},
        "files": {"paperkit-2d": ("skills/papercraft/assets/lib/paperkit-2d.js", "assets/paperkit-2d/paperkit-2d.js"),
                  "paperkit-2d-license": ("LICENSE", "assets/paperkit-2d/LICENSE")},
        "git_blobs": {"paperkit-2d": "480d3ad149141f46824ba6062bdbc915d163a229",
                      "paperkit-2d-license": "a0b2f2f7eb52d4d2a2986421fc64eca54a433b01"},
        "output": "paperkit-2d.mjs", "native": True,
    },
    "paper-motion": {
        "origin": {"source": None, "repository": "xikhar/papercraft", "license": "MIT",
                   "ref": "30e9aaff8aa244e2237f3ea8921952dcd2e8cda8"},
        "files": {"paper-motion": ("skills/papercraft/assets/lib/paper-motion.js", "assets/paper-motion/paper-motion.js"),
                  "paper-motion-license": ("LICENSE", "assets/paper-motion/LICENSE")},
        "git_blobs": {"paper-motion": "53e2aecf19b62452e1c46794ca054e44cbe4f40a",
                      "paper-motion-license": "a0b2f2f7eb52d4d2a2986421fc64eca54a433b01"},
        "output": "paper-motion.mjs", "native": True,
    },
    "exceljs": {
        "origin": {"source": "npm", "package": "exceljs", "version": "4.4.0", "license": "MIT",
                   "tarball_integrity": "sha512-XctvKaEMaj1Ii9oDOqbW/6e1gXknSY4g/aLCDicOXqBE4M0nRWkUu0PTp++UPNzoFY12BNHMfs/VadKIS6llvg=="},
        "files": {"exceljs": ("dist/exceljs.min.js", "assets/exceljs.min.js"),
                  "exceljs-license": ("LICENSE", "assets/exceljs.LICENSE.txt")},
        "output": "exceljs.mjs", "exports": ("Workbook", "default"),
        "entry": """import ExcelJS from './assets/exceljs.min.js';
export default ExcelJS;
export const Workbook = ExcelJS.Workbook;
""",
    },
    # 📈 plotly.js = the official full Plotly.js bundle, minified (公式の全部入りを圧縮したもの: upstream
    # dist/plotly.min.js 4.1.2, all 47 trace types), as one closed ES module. Not the unminified upstream source.
    "plotly": {
        "origin": {"source": None, "repository": "plotly/plotly.js", "license": "MIT",
                   "ref": "bea2af3a45cc1b8753120b00f7f719f03e6ae528"},
        "files": {"plotly": ("dist/plotly.min.js", "assets/plotly/plotly.min.js"),
                  "plotly-license": ("LICENSE", "assets/plotly/LICENSE")},
        "git_blobs": {"plotly": "4619cea89acb93064feb7cacca19798b352a7b77",
                      "plotly-license": "13ffac3c942fd6f6e8af7d4e58860bb306db3e2f"},
        "output": "plotly.js", "exports": ("default", "newPlot", "react", "purge", "renderFigure"),
        "entry": """// The verified upstream UMD explicitly writes window.Plotly even under CommonJS.
// esbuild resolves this literal require into the closed browser module, synchronously.
const priorPlotly = Object.getOwnPropertyDescriptor(globalThis, 'Plotly');
let Plotly;
try {
    Plotly = require('./assets/plotly/plotly.min.js');
} finally {
    if (priorPlotly) Object.defineProperty(globalThis, 'Plotly', priorPlotly);
    else delete globalThis.Plotly;
}
export default Plotly;
export const newPlot = (...args) => Plotly.newPlot(...args);
export const react = (...args) => Plotly.react(...args);
const themed = new WeakMap();
const release = root => { if (themed.has(root)) themed.get(root).paths = []; };
export const purge = root => (release(root), Plotly.purge(root));
// An axis line, tick, zero line and title take axis.color; Plotly's own default is a dark gray that a dark page hides.
function themeLayout(root, layout, state) {
    const {color} = getComputedStyle(root), grid = 'rgba(128,128,128,.3)', paths = ['font.color'];
    const dress = (part, pattern, prefix, always) => {
        const names = new Set([...always, ...Object.keys(part ?? {}).filter(name => pattern.test(name))]);
        return Object.fromEntries([...names].map(name => {
            if (part?.[name]?.color === undefined) paths.push(`${prefix}${name}.color`);
            return [name, {color, ...part?.[name], gridcolor: grid}];
        }));
    };
    const scenes = new Set(['scene', ...Object.keys(layout).filter(name => /^scene\\d+$/.test(name))]);
    Object.assign(layout, {paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)', font: {...layout.font, color}},
                  dress(layout, /^[xy]axis\\d+$/, '', ['xaxis', 'yaxis']));
    for (const name of scenes)
        layout[name] = {...layout[name], ...dress(layout[name], /^$/, `${name}.`, ['xaxis', 'yaxis', 'zaxis'])};
    Object.assign(state, {color, paths});
}
// A page can change its theme after the figure was drawn: only the inherited colors are drawn again, so a reader's zoom stays.
// A hidden figure has no size to draw into and waits until it is shown.
function followTheme(root) {
    const state = {color: '', paths: []}, follow = () => {
        const {color} = getComputedStyle(root);
        if (!root._fullLayout || !root.getClientRects().length || !state.paths.length || color === state.color) return;
        state.color = color;
        const drawn = path => path.split('.').slice(0, -1).reduce((part, key) => part?.[key], root._fullLayout);
        Plotly.relayout(root, Object.fromEntries(state.paths.filter(drawn).map(path => [path, color])));
    };
    const attributes = new MutationObserver(follow);
    for (const host of [document.documentElement, document.body]) attributes.observe(host, {attributes: true});
    matchMedia('(prefers-color-scheme: dark)').addEventListener('change', follow);
    new ResizeObserver(follow).observe(root);
    themed.set(root, state);
    return state;
}
export function renderFigure(root, figure, options = {}) {
    const layout = {...figure.layout, ...options.layout};
    release(root);
    if (options.inheritTheme === true) {
        for (const name of ['font', 'xaxis', 'yaxis']) layout[name] = {...figure.layout?.[name], ...options.layout?.[name]};
        layout.font = {family: getComputedStyle(root).fontFamily, ...layout.font};
        themeLayout(root, layout, themed.get(root) ?? followTheme(root));
    }
    return react(root, figure.data, layout, {...figure.config, ...options.config});
}
""",
    },
    # Mermaid 12's official IIFE is closed (no chunks). Replace only the
    # upstream global-export footer with an ESM entry, then use pinned esbuild.
    # npm integrity agrees in nlohmann/json f34c246 and github/gh-aw 99dfcb3.
    "mermaid": {
        "origin": {"source": "npm", "package": "mermaid", "version": "12.4.1", "license": "MIT",
                   "tarball_integrity": "sha512-8uCLCSeow+N6CrNzAB54lbNFipC1DOPXZeOTeSlfvJaNUohg0A9eebmJNxs4Ik/OyEDqmF2thvyCzkwkmNnTtg=="},
        "files": {"mermaid": ("dist/mermaid.min.js", "assets/mermaid/mermaid.min.js"),
                  "mermaid-notices": ("THIRD_PARTY_NOTICES", "assets/mermaid/THIRD_PARTY_NOTICES"),
                  "mermaid-license": ("LICENSE", "assets/mermaid/LICENSE")},
        "origins": {"mermaid-license": {"source": None, "repository": "mermaid-js/mermaid",
                                      "ref": "9667c1be1b0735890aa3d2663b4bc3a9cd5be613", "license": "MIT"}},
        "git_blobs": {"mermaid-license": "2e5daebd2ad0fb200080a27d98aec5f04902acdd"},
        "notices": ("mermaid-notices",),
        "output": "mermaid.min.mjs", "exports": ("default",),
        "iife_footer": 'globalThis["mermaid"] = globalThis.__esbuild_esm_mermaid_nm["mermaid"].default;',
        "entry": """const api = __esbuild_esm_mermaid_nm["mermaid"].default;
api.initialize({startOnLoad: false, securityLevel: 'strict', htmlLabels: false});
export default api;
""",
    },
    # ⚛️ Native ESM (official npm members), delivered unchanged; the tarball and Git blobs are pinned here.
    # The same builder acquires each file with js_adopt using the declared origin and destination.
    # PSD2Live's MIT WebGL player is already native ESM. The caller supplies
    # a compatible WASM runtime and .p2lrt rig; neither is redistributed here.
    "p2l": {
        "runtime_assets": "matching WASM and model",
        "origin": {"source": None, "repository": "tsunehimatoi/psd2live", "license": "MIT",
                   "ref": "e3d9a1edec5b8740e96689e7858add4fce95d466"},
        "files": {"p2l": ("targets/web/src/main/resources/io/github/psd2live/targets/web/p2l.js", "assets/p2l/p2l.js"),
                  "p2l-license": ("targets/web/LICENSE", "assets/p2l/LICENSE")},
        "git_blobs": {"p2l": "5c0649031b933b9857dbb7eccac17a564b56b474",
                      "p2l-license": "3f4f7b6ade3cabc45d3136b1c19c07a6e904e850"},
        "output": "p2l.mjs", "native": True,
    },
    "3dmol": {
        "origin": {"source": "npm", "package": "3dmol", "version": "2.5.5", "license": "BSD-3-Clause",
                   "tarball_integrity": "sha512-kqNHouGqq3YfW58174tdERvm0XYTmP0tavQKOqIw1ouc2OJ7epkXEFrtEkVXV0clBZT2Ze2xHRC/qxX0u0qCdw=="},
        "files": {"3dmol": ("build/3Dmol.es6-min.js", "assets/3dmol.mjs"),
                  "3dmol-license": ("LICENSE", "assets/3dmol.LICENSE.txt")},
        "git_blobs": {"3dmol": "30c9a7c786aba46ee801a4bcdf0b4d7136cba2af",
                      "3dmol-license": "1b2a16924434597c8df20bbcc8de544ecf11c794"},
        "output": "3dmol.mjs", "native": True,
    },
    "fflate": {
        "origin": {"source": "npm", "package": "fflate", "version": "0.8.3", "license": "MIT",
                   "tarball_integrity": "sha512-tbZNuJrLwGUp3zshBtdy4W+ORxZuIh8a5ilyIEQDC5rY1f3U20JMry0Ll3WBzU58EZKsEuJFXhb5gwv8CsPvgA=="},
        "files": {"fflate": ("esm/browser.js", "assets/fflate.mjs"),
                  "fflate-license": ("LICENSE", "assets/fflate.LICENSE.txt")},
        "git_blobs": {"fflate": "82af0fdb655f00655d2da3354c4533744edcde6e",
                      "fflate-license": "bd36874f34b9ae537f2bbc383fdf6e320dfafe98"},
        "output": "fflate.mjs", "native": True,
    },
    # Optional audio waveform display; the host still owns playback and the audio source.
    "wavesurfer": {
        "origin": {"source": "npm", "package": "wavesurfer.js", "version": "8.1.2", "license": "BSD-3-Clause",
                   "tarball_integrity": "sha512-c/hjdqWqoWTleFKJCnS4Ip0k0mvEDnT+mLpn3SGAcMUEn29rWCdYeFiZ5y4w4WCzImPjnU5xiQzKJMKkOBXFgg=="},
        "files": {"wavesurfer": ("dist/wavesurfer.esm.js", "assets/wavesurfer.mjs"),
                  "wavesurfer-license": ("LICENSE", "assets/wavesurfer.LICENSE.txt")},
        "git_blobs": {"wavesurfer": "5161c0a1dac2cc1f40c578e7a6a7a0438e9a16ac",
                      "wavesurfer-license": "88998ae68f38edb56942bc14533861b511b4e305"},
        "output": "wavesurfer.mjs", "native": True,
    },
    # 🧮 LaTeX → MathML (the browser draws MathML itself, so a page built with it ships no math JS).
    "temml": {
        "origin": {"source": "npm", "package": "temml", "version": "0.14.0", "license": "MIT",
                   "tarball_integrity": "sha512-tz1LW/5IZpThK8c7ZpdTSH/n56eAj+ThirLieErtKxYC3EKCIiB4sKdRUehAgH+fQmvIKqMfP3gqTLBdLpy9zw=="},
        "files": {"temml": ("dist/temml.mjs", "assets/temml.mjs"),
                  "temml-license": ("LICENSE", "assets/temml.LICENSE.txt")},
        "git_blobs": {"temml": "af99bd8ca153828aa16e05454ed12c8345ee9460",
                      "temml-license": "676c8a4728eb16d3a361abb167a5aeef5cf2321e"},
        "output": "temml.mjs", "native": True,
    },
    # 🏹 Arrow IPC bytes ↔ tables (zero dependencies): how a table crosses Python/Worker/page without becoming JSON.
    "flechette": {
        "origin": {"source": "npm", "package": "@uwdata/flechette", "version": "2.8.1", "license": "BSD-3-Clause",
                   "tarball_integrity": "sha512-HhmSXANXwSIGWxZjbom325agKhe0FWNE7pr1JAjtU6UjcXFf8amA48VHCwVgptfyv+ALStZhyCqDrVVvm/nTsw=="},
        "files": {"flechette": ("dist/flechette.mjs", "assets/flechette.mjs"),
                  "flechette-license": ("LICENSE", "assets/flechette.LICENSE.txt")},
        "git_blobs": {"flechette": "a8108ff2636dc78ae4229d72fe5ad2e3f0a390ab",
                      "flechette-license": "3455a133a470dc670c0f3aef0c5087c2dd8a5005"},
        "output": "flechette.mjs", "native": True,
    },
    # 🔢 NumPy's API as one ES module (array, zeros, matmul, mean, … ; no Pyodide): numerics for JS-side code.
    "numpy-ts": {
        "origin": {"source": "npm", "package": "numpy-ts", "version": "1.8.0", "license": "MIT",
                   "tarball_integrity": "sha512-ZhVAy86NHvUoxYS2Kbl2tOODXTXLafyuZG5TpvgGiv8H67ObS8v78RlQHqG5DBpv3tEWUhcd8kTgqBLnFXKjig=="},
        "files": {"numpy-ts": ("dist/numpy-ts.browser.js", "assets/numpy-ts.mjs"),
                  "numpy-ts-license": ("LICENSE", "assets/numpy-ts.LICENSE.txt")},
        "git_blobs": {"numpy-ts": "4cc745e606411e1d67a915b1dbe961ade736a150",
                      "numpy-ts-license": "9c277c3d5f5139c4d6e7ca04cd7031a8ce478d5d"},
        "output": "numpy-ts.mjs", "native": True,
    },
    # 🤗 Tokenizers, tensors and pipelines in the page. The module is closed; its ONNX Runtime engine (a 27 MB
    # .wasm) is the onnxruntime-web folder below: the page names where it is served.
    "transformers": {
        "runtime_assets": "ONNX Runtime Web engine and model for inference",
        "origin": {"source": "npm", "package": "@huggingface/transformers", "version": "4.3.2", "license": "Apache-2.0",
                   "tarball_integrity": "sha512-V3+dqf3iWlRYJ9I9GreM3zGQd0lAXnnoPeddmkOQYWAEE4l/+Fi6p7tx/qVUJlKQgLXGim2W76rTOzz+eC0i7g=="},
        "files": {"transformers": ("dist/transformers.min.js", "assets/transformers.mjs"),
                  "transformers-license": ("LICENSE", "assets/transformers.LICENSE.txt")},
        "git_blobs": {"transformers": "3713a217e10ab4cb21e1819c0697b034c0a9c6f6",
                      "transformers-license": "d645695673349e3947e8e5ae42332d0ac3164cd7"},
        "output": "transformers.mjs", "native": True,
    },
    # 🤗⚙️ Its engine, as onnxruntime-web publishes it at the version Transformers.js 4.3.2 asks for: a folder the page
    # names (env.backends.onnx.wasm.wasmPaths). The npm tarball carries no license file: that one comes from the
    # release's own commit.
    "onnxruntime-web": {
        "origin": {"source": "npm", "package": "onnxruntime-web", "version": "1.31.0-dev.20260914-8d85527a0",
                   "license": "MIT",
                   "tarball_integrity": "sha512-Iy7rtadoBgxS/LLvDr3QW38DB1PNXRnr0GJMcL0TAt7c9qjgVQl83UlGCVyeAnK2InpmW8Uc3PL8XIuqtDeF6g=="},
        "origins": {"onnxruntime-web-license": {"source": None, "repository": "microsoft/onnxruntime", "license": "MIT",
                                               "ref": "8d85527a010e294a26b274749f74294b2a32cec5"}},
        "files": {"onnxruntime-web-loader": ("dist/ort-wasm-simd-threaded.asyncify.mjs",
                                             "assets/onnxruntime-web/ort-wasm-simd-threaded.asyncify.mjs"),
                  "onnxruntime-web-wasm": ("dist/ort-wasm-simd-threaded.asyncify.wasm",
                                           "assets/onnxruntime-web/ort-wasm-simd-threaded.asyncify.wasm"),
                  "onnxruntime-web-license": ("LICENSE", "assets/onnxruntime-web/LICENSE")},
        "git_blobs": {"onnxruntime-web-loader": "db24b9639c1427b829e269f98381ffe850d3dce6",
                      "onnxruntime-web-wasm": "6eea0a75e0bf4f39f882fe2f8e0947f42bcd10f1",
                      "onnxruntime-web-license": "48bc6bb4996ac924359e8e28b9ae88970e5ed3fc"},
        "output": "onnxruntime-web", "folder": True,
    },
    # 🦆 SQL in the page. The main-thread module imports Arrow JS only to wrap results; here that import is closed
    # with a stub, and a result leaves as Arrow IPC bytes (queryIPC) for 🏹 Flechette to read. The engine is the
    # duckdb-eh folder below, built beside this module.
    "duckdb": {
        "runtime_assets": "duckdb-eh engine folder",
        "origin": {"source": "npm", "package": "@duckdb/duckdb-wasm", "version": "1.33.1-dev57.0", "license": "MIT",
                   "tarball_integrity": "sha512-ndn5l2EHq1PEMvCg8G6lRV0vjhSUcbqdM/niNBTTqH4/PyyUUVKbge0uUyCnj27b9SF/CiqBwDsgKLTqBvaxdw=="},
        "origins": {"duckdb-license": {"source": None, "repository": "duckdb/duckdb-wasm", "license": "MIT",
                                      "ref": "ef8a4f8912b6e7f62bc0cc490145ebd391b79e1f"}},
        "files": {"duckdb": ("dist/duckdb-browser.mjs", "assets/duckdb/duckdb-browser.mjs"),
                  "duckdb-license": ("LICENSE", "assets/duckdb/LICENSE")},
        "git_blobs": {"duckdb": "bf220290e183b72faf76eeadde5a9e8e0d47c2f8",
                      "duckdb-license": "4e1fbb7695a7e4fb679d654ce5391c1a20fa8c5f"},
        "output": "duckdb.mjs", "exports": ("open", "queryIPC"),
        "absent": {"apache-arrow": """const absent = () => {
    throw new Error('Arrow JS is not part of duckdb.mjs: use queryIPC(connection, sql) and read the bytes with Flechette');
};
export const RecordBatchReader = {from: absent};
export const tableToIPC = absent;
"""},
        "entry": """import {AsyncDuckDB, VoidLogger} from './assets/duckdb/duckdb-browser.mjs';
// The engine (a Worker script and its .wasm) is the duckdb-eh folder, beside this module unless the page says otherwise.
export async function open(engine = new URL('./duckdb-eh/', import.meta.url)) {
    const worker = new Worker(new URL('duckdb-browser-eh.worker.js', engine));
    const database = new AsyncDuckDB(new VoidLogger(), worker);
    try {   // a Worker script that cannot load only raises an event: without this race, open() would wait forever
        await Promise.race([database.instantiate(new URL('duckdb-eh.wasm', engine).href), new Promise((_, reject) =>
            worker.addEventListener('error', event => reject(new Error('DuckDB engine did not start: ' +
                (event.message || engine))), {once: true}))]);
    } catch (error) {
        await database.terminate();
        throw error;
    }
    return database;
}
// One statement's result as Arrow IPC bytes, straight from the engine.
export const queryIPC = (connection, sql) => connection.useUnsafe((bindings, id) => bindings.runQuery(id, sql));
""",
    },
    "duckdb-eh": {
        "origin": {"source": "npm", "package": "@duckdb/duckdb-wasm", "version": "1.33.1-dev57.0", "license": "MIT",
                   "tarball_integrity": "sha512-ndn5l2EHq1PEMvCg8G6lRV0vjhSUcbqdM/niNBTTqH4/PyyUUVKbge0uUyCnj27b9SF/CiqBwDsgKLTqBvaxdw=="},
        "origins": {"duckdb-eh-license": {"source": None, "repository": "duckdb/duckdb-wasm", "license": "MIT",
                                         "ref": "ef8a4f8912b6e7f62bc0cc490145ebd391b79e1f"}},
        "files": {"duckdb-eh-wasm": ("dist/duckdb-eh.wasm", "assets/duckdb-eh/duckdb-eh.wasm"),
                  "duckdb-eh-worker": ("dist/duckdb-browser-eh.worker.js", "assets/duckdb-eh/duckdb-browser-eh.worker.js"),
                  "duckdb-eh-license": ("LICENSE", "assets/duckdb-eh/LICENSE")},
        "git_blobs": {"duckdb-eh-wasm": "efc996499a9cc4503aac5987e5dc52fff06a134f",
                      "duckdb-eh-worker": "f8bcdce3304e22834d61b2c32be0c0cdc1478988",
                      "duckdb-eh-license": "4e1fbb7695a7e4fb679d654ce5391c1a20fa8c5f"},
        "output": "duckdb-eh", "folder": True,
    },
}

# 🎼 The sampled voices: real recordings as nbrosowsky/tonejs-instruments ships them (GitHub, one .mp3 per note, pinned
# commit and Git blobs; its edits are CC-BY 3.0, reviewed — its LICENSE.md and sample-source-info.txt travel with
# every folder). Only instruments whose original recording's licence was confirmed are here:
#   guitar            University of Iowa MIS (free for any use, no restrictions)
#   harmonium         Freesound 330410 by donyaquick (CC0)
#   every other one   VSCO 2 Community Edition, sgossner/VSCO-2-CE@4403009 on GitHub (CC0 1.0)
# voice → (icon, its folder there, {note: Git blob of <note>.mp3}); Cs4 = C♯4 = D♭4. Tone's Sampler plays a recorded
# note as recorded and re-pitches the nearest one for the rest. Each is delivered as a folder beside the Tone module.
SAMPLED = {
    "guitar": ("🎸", "guitar-acoustic", {
        "C4": "9649e0e9fd72608342c95e22a71609a96ad4dbf8", "Cs4": "52b104803b12e016d542c237edd6982e72fd69ba",
        "D4": "32c010d975402925b175c76bcbb3967a7738648a", "Ds4": "c9aaae1e7de648cbe50d5cd3a5ef52e862690df7",
        "E4": "4b22dcd424038c8f4632dc810cea7c1574a12180", "F4": "5cf6f4e7b518845bb3a4bc6e1f9cd59c5cab2fa5",
        "Fs4": "b7fdde7451a783e253254018d7734ca5db1b9519", "G4": "f2442ff4492f189c0203d1b72ef85a54ba5fb856",
        "Gs4": "627dbdcd4922a94828cae6b85b4185f8620e8d37", "A4": "1558019bfaefb164e250b204aabcffb8d77914ac",
        "As4": "2d0972a4e99c8389ec0200c60d4d63ede2c1b9ea", "B4": "9be9e04c3c8aedfe6ca1cfbaaecfdf8e20a4e679"}),
    "piano": ("🎹", "piano", {
        "C4": "9bb45377ea63ceb4409ec52ebd7d46f8342aafc0", "Cs4": "9a7799523b668f8ffed4c1b02619ef6e89a26759",
        "D4": "adfd8e88cb519c10efb2bdc83fc603727d72c617", "Ds4": "f148dff5aae377414767f9a8c1a3e2aff869ba2d",
        "E4": "a1e2e6f85d5cc19dee5d1bc35c8469ed084d2f50", "F4": "955fa757417a40c3ad1058885545bd4331c2749f",
        "Fs4": "f9e80e6f1d5a8fc18ce0e860700edbeef5bfcac1", "G4": "59e486f41d61c6bd30a804b6f7b84b2c82400335",
        "Gs4": "f2edcfeece3c2d7d4bcb18bb3e86175bc59552a3", "A4": "6fd3ccb03a4e602c399260920dac61be45f1283d",
        "As4": "b087e3879e4bcf6152800e344aa3548849d16e0c", "B4": "7198ab7010a8d40ff1e9e35500b10578e4e335c3"}),
    "harmonium": ("🪗", "harmonium", {
        "C4": "f8fa3d0dafaae80e59af145c325b29c592ca8cbe", "Cs4": "e4b9bed769e6b6409bbd8af13f031a2d10ef7fe1",
        "D4": "bb187bcbb3de07a0f9b718310505937742884b23", "Ds4": "c79c2fb20ceed244196accae3e50243431f538db",
        "E4": "a6ba447a1df88570cac5f0e3b24fedf707a3c7c6", "F4": "5975e579c35033831ba8b697ddaa23b365b3b9f0",
        "G4": "a37cdd1df4ab0443bc93ac44c80fbc3a50dea5ed", "Gs4": "51eedeecb4489638e112ea2cf41df9d74c037a7b",
        "A4": "994dd41c1758fd8e9a18b90168b21aefd10ddf29", "As4": "2be49acc295d4059f85f5088462b5d4c2b9e92c6",
        "B4": "32b91b650a407fbabbb33329c4e1518142c65470"}),
    "organ": ("⛪", "organ", {
        "C3": "31fe80db3e9facac0cc0455ea9c47b65ca61e38b", "Ds3": "2559dcc56a5886371e8d4e4b20ecb359e10ef856",
        "Fs3": "7256430f0a1526708850e61d2f2683d0e31fdc46", "A3": "42f1d2aa045f67525d234f595a93020ed083836c",
        "C4": "4e6142e7b9bde67c6448098704ec3fd9f2210171", "Ds4": "acf87b6bd496c0768bcd1ead835db8a065fd0407",
        "Fs4": "652d3bd364735dcf754e439f6543f7def9cff1bd", "A4": "af848614a6e19c7853ec203d3b3b5fd3f0bb86e0",
        "C5": "97c2eaccb5796019bbf4f1c5934a288e3e8fe2b7", "Ds5": "e2b4c98a6e1a6c54f476af886b8b20400de2d7ef",
        "Fs5": "ee664f2400ae59f16e3197f4f5fe8108b3c6309a", "A5": "5bda82d08fc5e1d88196bd1f479c6b3197c75d40"}),
    "harp": ("🎼", "harp", {
        "C3": "daad8dd7df79f2eeb087e3c05b68ba81d7d9b48f", "E3": "a551d2c78e7ab4fc4cb164d1e970ead43082dcd5",
        "G3": "ae2a7eda20ca4171adb8810c5f8bedfd64e55ce1", "B3": "7a3becc855d11f09993ab3769b29538e1751639f",
        "D4": "8e86df12b6987891609fc1600d7bd8330afb25e8", "F4": "adbb88ed404824f979d71fb09b578d669514a6d1",
        "A4": "d4d3a9c924e316fa792a939b49192224359ecbad", "C5": "8984e861eb23582f1beea27cab4fac7b9e9f870f",
        "E5": "6ff51cfcd022ce23a4599a8331fb3f20779b766a", "G5": "3b4acf65033dad9dd8a23013cdcb9234483f3417",
        "B5": "877df4f86aadceb5cf7f0cd9e8cc5cf9b4d7fa90"}),
    "violin": ("🎻", "violin", {
        "G3": "3c9454a1f4bf011293b05ce40b7e426b5450c716", "A3": "21df7a4ad23e176b58aefa8e4002adbd85b682a1",
        "C4": "a0d87d8f374d8d201df54ac15ba671a31674371b", "E4": "cc175581fbda73806292d8cec7830dc6563deb62",
        "G4": "820af1f52cd2a62f1e083a73b6b9ec2ff5fd739b", "A4": "fdec1284d2c24456315f3f2a6118b253241823ae",
        "C5": "7cdf4a5b2135fca006230772b85b6462fd58b596", "E5": "1a4351abef4cecab8235ab96d44dc6513df8b44c",
        "G5": "c559c09829cf35b37156f925b3e0cb3280101728", "A5": "c7d625bea4f7a3319ffe95d3a848237a07fea52c"}),
    "contrabass": ("🎻", "contrabass", {
        "C2": "032ae1ee3d8d59153a144ec7dc3e0d267be3a50f", "D2": "d519ab5ca0213a0a9fc13313890061313fa27d4b",
        "E2": "f445efe4ae4931b6c1c5ea5c77678128c3abbfc5", "Fs2": "c564618865b36331feb016a9619322af96a6ef2c",
        "Gs2": "27c43d10293c3bfb0472df8530a6386740829eef", "A2": "8c0f0e7e95bb19ba43287fa0af4b42f62ca08570",
        "Cs3": "ec65591107ec14c13d477ae5fd0b4d9495a9bdeb", "E3": "f3a4879660f4efff0c8dacf1a1e8676089f3dae5",
        "Gs3": "990b238bf2088a7d2d35d0190a4d2fc7bf68f720", "B3": "d942003bcfd8663cb8498028ef861962cfc16057"}),
    "flute": ("🪈", "flute", {
        "C4": "186f5822be429415df812af5b2c082275c05127c", "E4": "4292a74a0994f4f79c7fe8008e0c94f4a365eba2",
        "A4": "217d28967a9202a3530aa8df9043e21a317d83e4", "C5": "f184ace719a2b41e7d1011397acb5ef34bda8979",
        "E5": "89db47bf9ed935387d85808c539184192a5bc38c", "A5": "206f907797287fa48c3137f1d62be6c163bdd4e9",
        "C6": "83b86027fde989f9e433c151b86970c8fe74a936", "E6": "cae0be107a7bfb9f60b75a3b88f9444abf032f48",
        "A6": "836da103ea1e56d4603b161f72b6ab5fb1c96c77", "C7": "2f0d93a04145c0d90439d72d4898a26cf56026ea"}),
    "bassoon": ("🎶", "bassoon", {
        "G2": "82653724b3a7d9785482245b0b5bcfb3266f31cd", "A2": "4c9736749e4bf2212805662f5031b3dbdd64c0c6",
        "C3": "9fa479532f7bd7f1f598ccf9c12bbed0e2e3afa4", "G3": "b40f11069bb9340885f7b57611c4733cff5783a3",
        "A3": "9bfc03d095e47a52a631cd4bae9acecdb4e27555", "C4": "3d478215edf69ae5d56a4f3c5dcf01309f8ca822",
        "E4": "10eacdff115d3c0e3e0f55f4c54eaa118f42694d", "G4": "7965ef2674c8bb8a98046bd1d1d82b01401e6ceb",
        "A4": "4ad52c6542e3516dbb88856d8dab3db861ef2110", "C5": "b8c1f71c5a784f7179e962d6ef5c5e0af8619b54"}),
    "trumpet": ("🎺", "trumpet", {
        "F3": "c1f8976c6270bb3c47960ea506f6f4c33343c2b2", "A3": "adccf3824553b63e69bdeec9d2e01bef207c402a",
        "C4": "1d8e9c8892b5db8046a3e8b4d73e2ea6dad1ed18", "Ds4": "5e5b7716b01d5312c787d0867ab987e7d370281f",
        "F4": "dd670642a81fa3cc7a0b1a717f5107c588f49c5d", "G4": "61928c569d58308497e5dbc08f4d9f8269b76b44",
        "As4": "c35fac4f37b53b34bc040c4339ee48e0cbb099a0", "D5": "eed0884d1d0364019e448c9ef361735e79dae1a8",
        "F5": "5b2b954f532c6ed8b70a5d335a06b22b65c38116", "A5": "637be491dacef70e4ac21914eddc66b84af9d319",
        "C6": "5cc20282b9dcb9610ac6afd0ca7d03204a4b8876"}),
    "french-horn": ("📯", "french-horn", {
        "A1": "18eb74b181779687f7c15ff9215048e4192f9e85", "C2": "222acdee1b605d9899f87937a354e4ab2575e5bf",
        "Ds2": "73dd513b95ede2d3f2999bee8aea1d947cca5f91", "G2": "f170646833abd1bccc9a1a30054547249bea9411",
        "D3": "2d8bfaac0d8eed0876d3e0627862189230205435", "F3": "a1b47164567da38fcbb858fd4e3d0fe0298b04ca",
        "A3": "8859783b2f9fe528524dba668903777b827ee209", "C4": "b6f9493189009034d4a09085a3216d4acef8120e",
        "D5": "805ac1e858cb6449a38c3c796ff280e8ff1150f4", "F5": "14e2d7bcc1ba20298946b85f157e080b7bdded01"}),
    "trombone": ("🎺", "trombone", {
        "C3": "0fcb0c16188f27af0c900231cc55a4fd2add0872", "D3": "00cc0ba9070fcad71f30821fe10ac9fe7ba133e5",
        "Ds3": "9c3c496bf554862dc351ffbff96eb9a77904fd3f", "F3": "72210d9fecfdad029ed60bcfa2efa796b4de82a6",
        "Gs3": "ef3afc052424b9c63962094f7c782a0ad32b1b57", "As3": "cb19b147bb33471af0b88ab15db0ffa647ff605e",
        "C4": "7aefefeacd168137fd36bd7d70118fabfe908964", "Cs4": "90a9ec8f8cb222d1606d9e40c17f263ada29f23b",
        "D4": "379afbee7a7820ff9bc66c4cba31b35f3b1378a8", "Ds4": "80fd7e4cb2723a5c2b64d8aee3c356398d53edea",
        "F4": "60b882f8501c834e52f5dce7786f007db39b711a"}),
    "tuba": ("🎺", "tuba", {
        "F1": "c4fea9c09cc7faf6a0217742ed19b1bef894c80e", "As1": "847bf773c08f497b1b6a917fd4e24e47653db2a2",
        "Ds2": "3b06e12b27c2f218819afd27d1aa65171f3c6469", "F2": "21d1b48899b32a0af3f39d129540ec0f6f6b8062",
        "As2": "c00da206f3e2e6c7f5954fd0f7d30cb090a9a288", "D3": "fb269806bcaeb1135fb8f823e5a0feb8de4342a1",
        "F3": "dfd328a27b0c959e7d92d699b97afe38740c7788", "As3": "71b1c62237f5951a43f8b14e53ea1b38a35d724e",
        "D4": "7c121a91fea1bd897b2cb91b91a768bf38e375f8"}),
    "xylophone": ("🥁", "xylophone", {
        "G4": "a62330170a270e40bb520acd9ad6aed80a7c80e1", "C5": "82b721cdbe238dcca792bb6d45813862e1a195c0",
        "G5": "89060fad8029f5b12e173ace94993c1140662eb3", "C6": "b8cf585bb5749942cf784d299106d3e91342a103",
        "G6": "c5b78f7bcdde48a6c63d1fe81a7f239dc0f42db4", "C7": "f5c142158071d34da7d8ce4028d1a8207e07325b",
        "G7": "eaa225f9b01f5d700095b6277de01c1d9441f72a", "C8": "35df34340ea226d1a783dd9a887409ab70d34b9a"}),
}
ADOPTED.update({folder: {
    "origin": {"source": None, "repository": "nbrosowsky/tonejs-instruments", "license": "CC-BY-3.0",
               "license_reviewed": True, "ref": "622c2f1c32c8cfce4158ddc3eb26e518ddef37e5"},
    "files": {**{f"{folder}-{note.lower()}": (f"samples/{folder}/{note}.mp3", f"assets/{folder}/{note}.mp3")
                 for note in notes},
              f"{folder}-license": ("LICENSE.md", f"assets/{folder}/LICENSE.md"),
              f"{folder}-sources": ("sample-source-info.txt", f"assets/{folder}/sample-source-info.txt")},
    "git_blobs": {**{f"{folder}-{note.lower()}": blob for note, blob in notes.items()},
                  f"{folder}-license": "a41abbc4e9d8563bcee9a80ca73aedb4fa2fb7e3",
                  f"{folder}-sources": "cdc072f79253df1dcb2dc2a007710b2b62267ec6"},
    "output": folder, "folder": True,
} for _, folder, notes in SAMPLED.values()})

# 🥁 💿 The drum kit and the one-shot effects: recordings two GitHub repositories ship under a stated licence (pinned
# commit and Git blobs; the statement travels with its folder). What that statement does not cover is left out:
# ESC-50's classes outside ESC-10 are CC BY-NC, and Sonic Pi's misc_cineboom has no source page left.
#   sonic-pi   sonic-pi-net/sonic-pi etc/samples: Freesound recordings placed in the public domain (CC0 1.0); its
#              README.md says so and links every original
#   esc-10     karolpiczak/ESC-50, the ESC-10 subset (CC BY 3.0); its LICENSE credits each clip: 🐕 FX_Dog Barking.wav
#              by davidmenke and 🐓 cockeril.wav by Charliefarley, both CC0 originals from Freesound
# folder → (repository, commit, licence, its statement there and that file's Git blob, the recordings' directory,
# {file: Git blob}); voice → (icon, folder, {note: file}). The kit plays each drum on its General MIDI key; an effect
# plays its recording on C4, and Tone's Sampler re-pitches it for every other key.
RECORDED = {
    "sonic-pi": ("sonic-pi-net/sonic-pi", "5aeee7a2da0252f93f032c8ffddef9b9847c5a7e", "CC0-1.0",
                 "etc/samples/README.md", "137f0ff113ec09fd487182beaad8f82076a32742", "etc/samples", {
                     "drum_bass_hard.flac": "9ed00e338657e157e103868da0fb59c5cac30f8f",
                     "drum_snare_hard.flac": "d02f1332dcd82afd43fecde00f7ae87c6c496428",
                     "drum_cymbal_closed.flac": "8c886e135ec37e3b293112a144b556ef1b545d37",
                     "drum_cymbal_open.flac": "bcfee94874de2bb239debab5fcad5e47e40fffc6",
                     "drum_cymbal_hard.flac": "4650289911e4f977d1ec8da68265ad7a148c11f0",
                     "drum_tom_lo_hard.flac": "43f0ca6b483a1b7e58d0fdec5c705d535c08afc6",
                     "drum_tom_mid_hard.flac": "bc40cee8e967ad1cf503b4a9ca14d854af79d083",
                     "drum_tom_hi_hard.flac": "c52cd33688b9aae8b1218261843a275813530d2c",
                     "drum_cowbell.flac": "43e5f38ff7dbea88bfae5d583fce61b137bf8255",
                     "vinyl_scratch.flac": "e20b016e0338bda89ef0d534dd4597be5a0ceb9d",
                     "vinyl_backspin.flac": "4a9dc420949e129780ae5e0037e562decc22198d",
                     "misc_crow.flac": "d69fddb8954f606398318b8fa68f388b781d8aa0",
                     "perc_bell.flac": "da196669103f40a759a3259d29f9f77210f44377",
                     "perc_door.flac": "7933f2b72dd7a160e99a9dff871d49ed63840ccd",
                     "perc_swoosh.flac": "a00d499aa7510e4fb723483f159bbfc6768f0cd1",
                     "perc_snap.flac": "42a8478896928accd5b6fc5cf2ba563739b4f987"}),
    "esc-10": ("karolpiczak/ESC-50", "33c8ce9eb2cf0b1c2f8bcf322eb349b6be34dbb6", "CC-BY-3.0",
               "LICENSE", "7b7f93640c5d9c62c67bdd68a509991b4db61fbd", "audio", {
                   "5-231762-A-0.wav": "95e1b0e93e1612381a4e1ff9e272ab2c555f0ed4",
                   "1-34119-A-1.wav": "43de1c092e659313a0e5354b1553a7138feb97f5"}),
}
STAMPED = {
    "drums": ("🥁", "sonic-pi", {
        "C2": "drum_bass_hard.flac", "D2": "drum_snare_hard.flac", "F#2": "drum_cymbal_closed.flac",
        "A2": "drum_tom_lo_hard.flac", "A#2": "drum_cymbal_open.flac", "B2": "drum_tom_mid_hard.flac",
        "C#3": "drum_cymbal_hard.flac", "D3": "drum_tom_hi_hard.flac", "G#3": "drum_cowbell.flac"}),
    "scratch": ("💿", "sonic-pi", {"C4": "vinyl_scratch.flac"}),
    "backspin": ("⏪", "sonic-pi", {"C4": "vinyl_backspin.flac"}),
    "dog": ("🐕", "esc-10", {"C4": "5-231762-A-0.wav"}),
    "rooster": ("🐓", "esc-10", {"C4": "1-34119-A-1.wav"}),
    "crow": ("🐦", "sonic-pi", {"C4": "misc_crow.flac"}),
    "bell": ("🔔", "sonic-pi", {"C4": "perc_bell.flac"}),
    "door": ("🚪", "sonic-pi", {"C4": "perc_door.flac"}),
    "swoosh": ("💨", "sonic-pi", {"C4": "perc_swoosh.flac"}),
    "snap": ("🫰", "sonic-pi", {"C4": "perc_snap.flac"}),
}
ADOPTED.update({folder: {
    "origin": {"source": None, "repository": repository, "license": licence, "ref": ref,
               **({} if licence == "CC0-1.0" else {"license_reviewed": True})},   # CC0 needs no review flag (js_adopt)
    "files": {**{f"{folder}-{Path(name).stem.lower().replace('_', '-')}": (f"{directory}/{name}", f"assets/{folder}/{name}")
                 for name in blobs},
              f"{folder}-license": (statement, f"assets/{folder}/{Path(statement).name}")},
    "git_blobs": {**{f"{folder}-{Path(name).stem.lower().replace('_', '-')}": blob for name, blob in blobs.items()},
                  f"{folder}-license": statement_blob},
    "output": folder, "folder": True,
} for folder, (repository, ref, licence, statement, statement_blob, directory, blobs) in RECORDED.items()})

# 🎛 The registered voices: name → icon, the Tone instrument this module exports and its options. A player builds
# ``new module[instrument]({...options, volume})`` and awaits ``loaded()``; the receipt lists them, so a page can offer
# them before Tone loads. A sampled voice is a Sampler of its adopted recordings: its ``baseUrl`` is resolved against
# the module, so its folder is built beside it (``build.py tone OUT --adopt-tool ADOPT`` delivers them all).
VOICES = {
    "sine": {"icon": "〰️", "instrument": "Synth", "options": {"oscillator": {"type": "sine"}}},
    "triangle": {"icon": "🔺", "instrument": "Synth", "options": {"oscillator": {"type": "triangle"}}},
    "square": {"icon": "🟥", "instrument": "Synth", "options": {"oscillator": {"type": "square"}}},
    "sawtooth": {"icon": "🪚", "instrument": "Synth", "options": {"oscillator": {"type": "sawtooth"}}},
    **{voice: {"icon": icon, "instrument": "Sampler", "options": {
        "urls": {note.replace("s", "#"): f"{note}.mp3" for note in notes},   # Cs4.mp3 plays C#4 (= D♭4)
        "baseUrl": f"./{folder}/", "release": 1}} for voice, (icon, folder, notes) in SAMPLED.items()},
    **{voice: {"icon": icon, "instrument": "Sampler", "options": {"urls": notes, "baseUrl": f"./{folder}/", "release": 1}}
       for voice, (icon, folder, notes) in STAMPED.items()},
}
TONE_ENTRY = """import {Context} from 'tone/build/esm/core/context/Context.js';
import {getContext, setContext, start as startTone} from 'tone/build/esm/core/Global.js';
export {Synth} from 'tone/build/esm/instrument/Synth.js';
export {Sampler} from 'tone/build/esm/instrument/Sampler.js';
import {ToneAudioBuffer} from 'tone/build/esm/core/context/ToneAudioBuffer.js';
export const loaded = () => ToneAudioBuffer.loaded();   // every Sampler buffer has arrived
export const voices = """ + json.dumps(VOICES, ensure_ascii=False) + """;
for (const {options} of Object.values(voices))
    if (options.baseUrl) options.baseUrl = new URL(options.baseUrl, import.meta.url).href;
export {getContext};
export const now = () => getContext().now();
let configured = false;
export function start() {
    if (!configured) {
        setContext(new Context({clockSource: 'timeout'}));
        configured = true;
    }
    return startTone();
}
"""
TONE_EXPORTS = ("Synth", "Sampler", "loaded", "voices", "start", "now", "getContext")
# 🎨 The registered grammars of the build-time highlighter (TextMate grammars and VS Code themes, as Shiki ships them).
# Its HTML carries both themes' colors inline as light-dark(), so a page follows its color-scheme with no highlighter
# JS or CSS; the JavaScript regex engine keeps the module free of .wasm.
SHIKI_LANGUAGES = ("python", "javascript", "typescript", "json", "shellscript", "html", "css", "yaml", "toml", "diff",
                   "sql", "markdown")
SHIKI_ENTRY = "".join(f"import l{i} from 'shiki/langs/{name}.mjs';\n" for i, name in enumerate(SHIKI_LANGUAGES)) + """
import {createHighlighterCoreSync} from 'shiki/core';
import {createJavaScriptRegexEngine} from 'shiki/engine/javascript';
import light from 'shiki/themes/github-light.mjs';
import dark from 'shiki/themes/github-dark.mjs';
const highlighter = createHighlighterCoreSync({
    themes: [light, dark], engine: createJavaScriptRegexEngine(),
    langs: [""" + ", ".join(f"l{i}" for i in range(len(SHIKI_LANGUAGES))) + """],
});
export const languages = highlighter.getLoadedLanguages();   // the names above and their aliases (py, js, bash, yml …)
export function codeToHtml(code, options = {}) {
    return highlighter.codeToHtml(code, {lang: 'text', themes: {light: 'github-light', dark: 'github-dark'},
                                         defaultColor: 'light-dark()', ...options});
}
"""



def _node(*argv, cwd=HERE, stdin=None):
    return _cli.run_command(
        _cli.Command([os.environ.get("NODE", "node"), *map(str, argv)]),
        cwd=cwd, stdin=stdin, timeout=120, check=True, max_output_bytes=2_000_000,
    ).stdout


def _bundle(entry, out, *, cwd, exports, absent=None):
    """Delegate bundling to the pinned esbuild; require one self-contained ESM.

    ``absent`` maps an import the delivery leaves out to the stub module that stands in for it."""
    with tempfile.TemporaryDirectory() as tmp:
        meta = Path(tmp) / "meta.json"
        stubs = []
        for index, (specifier, text) in enumerate((absent or {}).items()):
            stub = Path(tmp) / f"absent-{index}.mjs"
            stub.write_text(text, encoding="utf-8")
            stubs.append(f"--alias:{specifier}={stub}")
        _node(HERE / "node_modules/esbuild/bin/esbuild",
              "--bundle", "--minify", "--format=esm", "--platform=browser", "--target=es2022",
              "--legal-comments=eof", "--log-level=warning", f"--metafile={meta}", *stubs,
              f"--outfile={out}", cwd=cwd, stdin=entry)
        result = json.loads(meta.read_text(encoding="utf-8"))
    outputs = list(result["outputs"].values())
    if len(outputs) != 1 or outputs[0]["imports"] or set(outputs[0]["exports"]) != set(exports):
        raise ValueError("expected exactly one closed ES module with the declared exports")
    return result["inputs"]


def _measure(*paths):
    node, *metrics = json.loads(_node(
        "-p", "JSON.stringify([process.versions.node,...process.argv.slice(1).map(f=>{"
        "const data=require('fs').readFileSync(f);return {bytes:data.length,"
        "gzip_bytes:require('zlib').gzipSync(data).length,"
        "sha256:require('crypto').createHash('sha256').update(data).digest('hex')}})])", *paths))
    return node, metrics


def _write_report(path, report):
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def _bundled_licenses(inputs, path):
    """Write the license of every locked package that went into a bundle; return those package names."""
    packages = sorted({m.group(1) for m in (re.search(r"node_modules/((?:@[^/]+/)?[^/]+)", name)
                                          for name in inputs) if m})
    licenses = []
    for name in packages:
        root = HERE / "node_modules" / name
        package = json.loads((root / "package.json").read_text(encoding="utf-8"))
        found = next((root / c for c in ("LICENSE.md", "LICENSE", "LICENSE.txt", "license", "license.md")
                      if (root / c).is_file()), None)
        text = found.read_bytes().decode("utf-8", "replace") if found else ""
        if not text:
            # splaytree 0.1.4 publishes the MIT notice only inside its README.
            readme = next((root / c for c in ("Readme.md", "README.md") if (root / c).is_file()), None)
            notice = readme.read_text(encoding="utf-8") if readme else ""
            marker = "The MIT License (MIT)"
            if package.get("license") == "MIT" and marker in notice and "Permission is hereby granted" in notice:
                text = notice[notice.index(marker):]
        if not text:
            raise ValueError("license missing for " + name)
        licenses.append(f"{name}@{package['version']} ({package['license']})\n{text}")
    path.write_bytes("\n\n----------------\n\n".join(licenses).encode("utf-8"))
    return packages


def build_webgpu(out):
    """Copy the optional browser WebGPU connection. No adapter is required to build it."""
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    source = HERE / "webgpu.mjs"
    data = source.read_bytes()
    target = out / "webgpu.mjs"
    target.write_bytes(data)
    license_bytes = (ROOT / "LICENSE").read_bytes()
    (out / "webgpu.LICENSE.txt").write_bytes(license_bytes)
    module = {"bytes": len(data), "gzip_bytes": len(gzip.compress(data, mtime=0)),
              "sha256": hashlib.sha256(data).hexdigest()}
    return _write_report(out / "webgpu.build.json", {
        "schema": "makimono-webgpu-build/1", "native": True, "module": module,
        "exports": ["probeWebGPU", "clearAndRead"],
        "fallback": "missing adapter leaves WebGL, Canvas, or text",
    })


def build_shiki(out):
    """🎨 One closed build-time highlighter from the locked Shiki: codeToHtml(code, {lang}) returns colored HTML."""
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    pins = json.loads((HERE / "package.json").read_text(encoding="utf-8"))
    target = out / "shiki.mjs"
    exports = ("codeToHtml", "languages")
    packages = _bundled_licenses(_bundle(SHIKI_ENTRY, target, cwd=HERE, exports=exports), out / "shiki.LICENSE.txt")
    node, (bundle,) = _measure(target)
    return _write_report(out / "shiki.build.json", {
        "schema": "makimono-shiki-build/1", "node": node, "shiki": pins["dependencies"]["shiki"],
        "esbuild": pins["devDependencies"]["esbuild"], "exports": list(exports), "languages": list(SHIKI_LANGUAGES),
        "themes": {"light": "github-light", "dark": "github-dark"}, "packages": packages, "bundle": bundle,
        "lock_sha256": hashlib.sha256((HERE / "package-lock.json").read_bytes()).hexdigest()})


def build_tone(out):
    """Preserve the existing PSWB playback exports and output names; 🎛 the registered VOICES go in the module and the receipt."""
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    pins = json.loads((HERE / "package.json").read_text(encoding="utf-8"))
    target = out / "tone-studio.min.js"
    packages = _bundled_licenses(_bundle(TONE_ENTRY, target, cwd=HERE, exports=TONE_EXPORTS),
                                 out / "tone-studio.LICENSE.txt")
    node, (subset, full_umd) = _measure(target, HERE / "node_modules/tone/build/Tone.js")
    # Existing receipt fields and schema are kept for consumers of this artifact.
    report = {"schema": "pswb-audio-build/1", "node": node, "tone": pins["dependencies"]["tone"],
              "esbuild": pins["devDependencies"]["esbuild"], "exports": list(TONE_EXPORTS), "voices": VOICES,
              "packages": packages, "subset": subset, "full_umd": full_umd,
              "lock_sha256": hashlib.sha256((HERE / "package-lock.json").read_bytes()).hexdigest()}
    return _write_report(out / "tone-studio.build.json", report)


def oss(*names):
    """📜 The OSS the named modules are built from (every module's, without names), each repository once:
    ``{name, version, license, href}``, ``name`` its GitHub ``owner/repo`` and ``href`` that repository's page — Tone and Shiki
    from package-lock.json, an adopted module's from its ``origin`` and ``origins`` (an npm release's from where it is developed),
    Tone's recorded voices from their folders. A page's 🚪 lists them (PySaiyanWeBoo ``add_site_chrome(site={"doors": …})``)."""
    lock = json.loads((HERE / "package-lock.json").read_text(encoding="utf-8"))["packages"]

    # 🐙 where each npm release is developed: its registry metadata's GitHub repository
    github = {"tone": "Tonejs/Tone.js", "shiki": "shikijs/shiki", "roughjs": "pshihn/rough", "motion": "motiondivision/motion",
              "mediabunny": "Vanilagy/mediabunny", "jimp": "jimp-dev/jimp", "@tonejs/midi": "Tonejs/Midi",
              "opensheetmusicdisplay": "opensheetmusicdisplay/opensheetmusicdisplay",
              "exceljs": "exceljs/exceljs", "mermaid": "mermaid-js/mermaid", "3dmol": "3dmol/3Dmol.js",
              "fflate": "101arrowz/fflate", "qrcode-generator": "kazuhikoarase/qrcode-generator", "qr": "paulmillr/qr", "wavesurfer.js": "katspaugh/wavesurfer.js", "temml": "ronkok/Temml",
              "@uwdata/flechette": "uwdata/flechette", "numpy-ts": "dupontcyborg/numpy-ts",
              "@mediapipe/tasks-vision": "google-ai-edge/mediapipe", "@huggingface/transformers": "huggingface/transformers.js", "onnxruntime-web": "microsoft/onnxruntime",
              "@duckdb/duckdb-wasm": "duckdb/duckdb-wasm",
              "@dimforge/rapier3d-compat": "dimforge/rapier", **dict.fromkeys(
                  ("@recast-navigation/core", "@recast-navigation/generators", "@recast-navigation/wasm"),
                  "isaac-mason/recast-navigation-js")}

    def row(repository, version, license_id):
        return {"name": repository, "version": version, "license": license_id, "href": f"https://github.com/{repository}"}

    def rows(name):
        if name in ("tone", "shiki"):
            locked = lock[f"node_modules/{name}"]
            yield row(github[name], locked["version"], locked["license"])
            for voice in VOICES.values() if name == "tone" else ():
                if "baseUrl" in voice["options"]:
                    yield from rows(voice["options"]["baseUrl"][2:-1])
            return
        if name not in ADOPTED:
            raise ValueError(f"no module named {name!r}")
        for origin in (ADOPTED[name]["origin"], *ADOPTED[name].get("origins", {}).values()):
            yield (row(github[origin["package"]], origin["version"], origin["license"]) if origin["source"] == "npm" else
                   row(origin["repository"], origin["ref"][:7], origin["license"]))

    found = {}
    for name in names or ("tone", "shiki", *ADOPTED):
        for found_row in rows(name):
            found.setdefault(found_row["href"], found_row)
    return list(found.values())


def _archify_module(name, exports, stage):
    read = runpy.run_path(str(ROOT / "makimonolib/vendor_support.py"))["json_structure"]()
    catalog = read.parse_toon((HERE / "archify-pins.toon").read_bytes())
    if not isinstance(catalog, dict) or set(catalog) != {"schema", "core", "viewer"} or catalog["schema"] != "makimono-archify-pins/1":
        raise ValueError("invalid archify pin catalog")
    groups = {}
    seen = set()
    for group in ("core", "viewer"):
        rows = catalog[group]
        if not isinstance(rows, list) or not rows:
            raise ValueError("invalid archify pin rows")
        pins = {}
        for row in rows:
            if not isinstance(row, dict) or set(row) != {"path", "blob"} or not isinstance(row["path"], str) or not isinstance(row["blob"], str) or not re.fullmatch(r"[0-9a-f]{40}", row["blob"]) or row["path"] in seen:
                raise ValueError("invalid or duplicate archify pin")
            path = row["path"]
            if not path or path.startswith("/") or "\\" in path or ":" in path or any(ord(c) < 32 for c in path) or any(part in ("", ".", "..") for part in path.split("/")):
                raise ValueError("invalid archify source path")
            seen.add(path)
            pins[path] = row["blob"]
        groups[group] = pins
    pins = groups["core"]
    required = {"archify/renderers/architecture/architecture-compiler.mjs", "LICENSE", "NOTICE", "LICENSE-MIT", "THIRD_PARTY_NOTICES.md"}
    if not required <= pins.keys():
        raise ValueError("missing required archify source pins")
    if name == "archify-viewer":
        pins.update(groups["viewer"])
    keys = {"archify/renderers/architecture/architecture-compiler.mjs": name,
            "LICENSE": name + "-license", "NOTICE": name + "-notice",
            "LICENSE-MIT": name + "-mit", "THIRD_PARTY_NOTICES.md": name + "-third-party"}
    files, blobs = {}, {}
    for path, sha in pins.items():
        key = keys.get(path, name + "-" + path.lower().replace("/", "-"))
        if key in files:
            raise ValueError("colliding archify source key")
        files[key] = (path, f"assets/{name}/" + path)
        blobs[key] = sha
    return {"origin": ADOPTED["archify"]["origin"], "files": files, "git_blobs": blobs,
            "notices": tuple(keys[path] for path in ("NOTICE", "LICENSE-MIT", "THIRD_PARTY_NOTICES.md")),
            "output": name + ".mjs", "exports": exports, "stage": stage}


_archify = runpy.run_path(str(HERE / "archify.py"))
ADOPTED["archify-svg"] = _archify_module("archify-svg", ("renderSvg", "renderDiagram"), _archify["stage"])
ADOPTED["archify-viewer"] = _archify_module(
    "archify-viewer", ("renderViewer", "renderStory", "exportWebM", "resourceImpact", "renderImpact"), _archify["stage_viewer"])


def file_origin(provider, key):
    """Where one declared file comes from: the provider's origin, unless that file names its own (``origins``)."""
    return provider.get("origins", {}).get(key, provider["origin"])


def prepare_adopted(name, root, adopt_tool):
    """Stage declared upstream files with js_adopt and its CCCC npm tarball cache."""
    provider = ADOPTED[name]
    root, adopt_tool = Path(root).resolve(), Path(adopt_tool).resolve()
    root.mkdir(parents=True, exist_ok=True)
    for key, (path, destination) in provider["files"].items():
        origin = file_origin(provider, key)
        target = Path(destination)
        if origin["source"] == "npm":
            command = ("add-npm", origin["package"], origin["version"])
            rename = ("--as", target.name, "--npm-cache-provider", str(ROOT / "makimonolib/_cacherecycle.py"))
        elif origin["source"] is None:
            command = ("add", origin["repository"], origin["ref"])
            if target.name != Path(path).name:
                raise ValueError("Git adoption must retain the source filename")
            rename = ()
        else:
            raise ValueError("unsupported adoption source")
        try:
            _cli.run_command(
                _cli.Command([sys.executable, "-S", str(adopt_tool), "--root", str(root),
                              *command, path, "--name", key, *rename,
                              "--dest", target.parent.as_posix(), "--license", origin["license"],
                              *(("--allow-license",) if origin.get("license_reviewed") else ())]),
                cwd=root, timeout=180, check=True, max_output_bytes=4_000_000,
            )
        except subprocess.CalledProcessError as error:
            # js_adopt owns download diagnostics. Relay only its complete, fixed
            # error line; never forward response text, URLs or arbitrary stderr.
            diagnostic = error.stderr if isinstance(error.stderr, str) else ""
            if error.returncode == 2 and re.fullmatch(
                r"error: download failed: (?:HTTP [1-5][0-9]{2}|HTTP error|invalid content length|"
                r"byte limit exceeded|incomplete response|response timeout|transport error|HTTP protocol error|"
                r"total deadline exceeded|reader error)\r?\n", diagnostic,
            ):
                print(diagnostic.rstrip("\r\n"), file=sys.stderr)
            else:
                print("error: JS adoption subprocess failed without a recognized download diagnostic", file=sys.stderr)
            raise
    for kept, (url, size, sha256) in provider.get("models", {}).items():    # 🧠 weights a folder serves beside its engine
        _prepare_model()(url, root / "assets" / name / kept, sha256=sha256, size=size)


def _prepare_model():
    sys.path.insert(0, str(ROOT))
    try:
        from makimonolib.model_prepare import prepare_model_file
    finally:
        sys.path.remove(str(ROOT))
    return prepare_model_file


def adopted_sources(name, lock):
    """Select exact declared upstream files from a canonical js-adopt receipt."""
    provider = ADOPTED[name]
    expected = provider["files"]
    if lock.get("schema") != "js-adopt/1" or not isinstance(lock.get("files"), list):
        raise ValueError("expected js-adopt/1")
    selected = {}
    for row in lock["files"]:
        key = row.get("name")
        if key not in expected:
            continue
        if (key in selected or any(row.get(k) != v for k, v in file_origin(provider, key).items())
                or (row.get("path"), row.get("destination")) != expected[key]):
            raise ValueError(f"{name} adoption differs from the declared release")
        selected[key] = row
    if set(selected) != set(expected):
        raise ValueError(f"missing {name} adoption files")
    return selected


def verify_original_blobs(name, root, sources):
    """Verify independently pinned Git object identities before bundling."""
    blobs = ADOPTED[name].get("git_blobs", {})
    for key, expected in blobs.items():
        raw = (root / sources[key]["destination"]).read_bytes()
        digest = hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()
        if digest != expected:
            raise ValueError(f"{name} original Git blob mismatch: {key}")


def _threadfit_pattern_entry(original):
    """Export the pinned classic script. The contour arithmetic stays upstream."""
    source = original.read_text(encoding="utf-8")
    if ("function patternSet(" not in source or "function reflections(" not in source
            or "\nexport " in source or "\nimport " in source):
        raise ValueError("ThreadFit Patterns.js surface changed")
    return source + "\nexport {patternSet, reflections};\n"


def _threadfit_cut_entry(original):
    """Embed the pinned Cut.wasm and supply the WASI random import it declares."""
    raw = original.read_bytes()
    if raw[:4] != b"\0asm":
        raise ValueError("ThreadFit Cut.wasm is not a WebAssembly module")
    encoded = base64.b64encode(raw).decode("ascii")
    return """const wasmBase64 = %s;
export async function openCut() {
    const binary = atob(wasmBase64);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    let memory;
    const result = await WebAssembly.instantiate(bytes, {wasi_snapshot_preview1: {
        random_get(pointer, length) {
            crypto.getRandomValues(new Uint8Array(memory.buffer, pointer, length));
            return 0;
        },
    }});
    memory = result.instance.exports.memory;
    result.instance.exports._initialize?.();
    return result.instance.exports;
}
""" % json.dumps(encoded)



# CVAT's 2D annotation canvas only. The server, UI, and 3D canvas stay out.
# svg.js namespace imports are rewritten to the default export so esbuild can
# bundle the pinned UMD build; Fabric is taken from its browser distribution.
_CVAT_CANVAS_COMMIT = "10e1daac168dc7afe073000a743c4de7ce596e62"
_CVAT_CANVAS_FILES = {
    "autoborderHandler.ts": "51363b93c25be165e9f347831d864b02c6fc93d9",
    "canvas.ts": "bed0bab1aba604b0caa186ddc38345bd1022b13e",
    "canvasController.ts": "8b04bb4b960a2de6a45f256ea02a75810bc2d3fa",
    "canvasModel.ts": "8595761c6ffd1a9c6728245d73e80f631c936fa3",
    "canvasView.ts": "bf28189cc196e80c3402804b696a424dc9bd17a1",
    "consts.ts": "1e39c1316879850acabc6cd432a91b05702103e2",
    "crosshair.ts": "5b7a55d234d661dbb11adc48177f9d63c0db6550",
    "cuboid.ts": "19addc0ef6d36f7be0ee7978b9306321f975087c",
    "drawHandler.ts": "ea72b5a355d95214ef308b61e7abadb078fc638b",
    "editHandler.ts": "c8b9c7621091b00c45ac9cfd9bcb2abb3dcb8103",
    "groupHandler.ts": "ffa1a2694be1b0ffc8e3c87741e1466bd8a6ef02",
    "interactionHandler.ts": "8334e5276c47b86fc8b9b446b2efe88ceaa316fc",
    "masksHandler.ts": "ad20a62731e911ee158004c431261a7a1c1b3ef0",
    "master.ts": "92fa053f35f6393fe21b1a9b24395be78eb18076",
    "mergeHandler.ts": "0fd39eda4990f557843c00bbfeb9cf8ffa24309c",
    "objectSelector.ts": "2b262cbc6f39789f378853b5230b0b1b57508325",
    "paste.ts": "634387569d77053727805ea615b580eaed11d45f",
    "regionSelector.ts": "aafee5de8cdaade47a95fd66eb7d0fbf0a8c9524",
    "rotatedShapeFitter.ts": "a3598756b9d8111e3e0f66dd6ef7e11f2890b47a",
    "selectHandler.ts": "bd70987a5700a20d008c98c0562bc955294d3f65",
    "shared.ts": "a495df1b12123b7182c5fcbf3a8635b865087dbc",
    "sliceHandler.ts": "3388821afe74a010bdaa5b93a62e3132bb673f07",
    "splitHandler.ts": "d4e0f9e4693857a2f9e9d5bf57fd322ddbcdbd20",
    "svg.patch.ts": "c029a315c96820b49dd704a2a2fdc375007fac4a",
    "zoomHandler.ts": "02e9e2ba308a063bd4aeab5acc96858d8b8dd42e",
    "canvas.scss": "70f1b6e4cb9903ae8b1170395eb88ff07d64db63",
}
_CVAT_CANVAS_EXPORTS = (
    "Canvas", "RectDrawingMethod", "CuboidDrawingMethod", "CanvasMode",
    "CanvasHistorySource", "CanvasEditOperation", "finalizePastedShapePoints",
)


def _cvat_canvas_stage(root, work):
    """Stage the pinned canvas sources. Annotation drawing stays in CVAT."""
    sass = HERE / "node_modules/sass/sass.js"
    fabric = HERE / "node_modules/fabric/dist/fabric.min.js"
    if not sass.is_file() or not fabric.is_file():
        raise ValueError("cvat-canvas build needs the locked Sass compiler and Fabric browser build; run npm ci")
    typescript = work / "typescript"
    typescript.mkdir()
    rewritten_svg = 0
    rewritten_fabric = 0
    for name in _CVAT_CANVAS_FILES:
        source = (root / name).read_text(encoding="utf-8")
        if name.endswith(".ts"):
            updated = source.replace("import * as SVG from 'svg.js';", "import SVG from 'svg.js';")
            rewritten_svg += source.count("import * as SVG from 'svg.js';")
            fabric_import = "from 'fabric'"
            if fabric_import in updated:
                rewritten_fabric += updated.count(fabric_import)
                updated = updated.replace(fabric_import, "from " + json.dumps(fabric.as_posix()))
            if name == "canvas.ts":
                style_import = "import '../scss/canvas.scss';"
                if updated.count(style_import) != 1:
                    raise ValueError("cvat-canvas style import changed")
                updated = updated.replace(style_import, "import '../style.mjs';")
            (typescript / name).write_text(updated, encoding="utf-8")
    if rewritten_svg != 14 or rewritten_fabric != 2:
        raise ValueError("cvat-canvas import surface changed")
    css = work / "canvas.css"
    _node(sass, "--no-source-map", "--quiet", root / "canvas.scss", css, cwd=work)
    (work / "style.mjs").write_text(
        "const css = " + json.dumps(css.read_text(encoding="utf-8")) + ";\n"
        "if (typeof document !== 'undefined') {\n"
        "  const style = document.createElement('style');\n"
        "  style.setAttribute('data-cvat-canvas', '');\n"
        "  style.textContent = css;\n"
        "  document.documentElement.appendChild(style);\n"
        "}\n",
        encoding="utf-8",
    )
    modules = work / "node_modules"
    if not modules.exists():
        modules.symlink_to(HERE / "node_modules", target_is_directory=True)
    names = ", ".join(_CVAT_CANVAS_EXPORTS)
    return "export { " + names + " } from './typescript/canvas.ts';\n"


ADOPTED["cvat-canvas"] = {
    "origin": {"source": None, "repository": "cvat-ai/cvat", "license": "MIT", "ref": _CVAT_CANVAS_COMMIT},
    "files": {
        **{("cvat-canvas" if name == "canvas.ts" else "cvat-canvas-" + name.lower().replace(".", "-")):
           (("cvat-canvas/src/typescript/" + name) if name.endswith(".ts") else "cvat-canvas/src/scss/canvas.scss",
            "assets/cvat-canvas/" + name)
           for name in _CVAT_CANVAS_FILES},
        "cvat-canvas-license": ("LICENSE", "assets/cvat-canvas/LICENSE"),
    },
    "git_blobs": {
        **{("cvat-canvas" if name == "canvas.ts" else "cvat-canvas-" + name.lower().replace(".", "-")): blob
           for name, blob in _CVAT_CANVAS_FILES.items()},
        "cvat-canvas-license": "9af4363dbc9c706c640f2a15612e5c2dc70f734f",
    },
    "output": "cvat-canvas.mjs",
    "exports": _CVAT_CANVAS_EXPORTS,
    "stage": _cvat_canvas_stage,
    "bundled_licenses": True,
}

ADOPTED["threadfit-patterns"]["entry"] = _threadfit_pattern_entry
ADOPTED["threadfit-cut"]["entry"] = _threadfit_cut_entry


def _gnm_widget_entry(original, marker, global_name, exports, classic_root=None):
    """Export the pinned GNM widget. Depiction stays in the upstream script."""
    source = original.read_text(encoding="utf-8")
    if marker not in source or f"{global_name} =" not in source or "\nexport " in source:
        raise ValueError(global_name + " surface changed")
    if classic_root:
        # A classic script's `this` is the global. An ES module's `this` is undefined.
        if source.count(classic_root) != 1:
            raise ValueError(global_name + " root changed")
        source = source.replace(classic_root, classic_root.replace(": this)", ": globalThis)"))
    names = ", ".join(exports)
    return (
        source
        + "\nconst api = globalThis." + global_name + ";\n"
        + "if (!api) throw new Error(" + json.dumps(global_name + " was not installed") + ");\n"
        + "export const { " + names + " } = api;\n"
    )


ADOPTED["gnm-sec5"]["entry"] = lambda original: _gnm_widget_entry(
    original, "function unpackModelData(", "GNMSec5Demo",
    ("mount", "GNMSolver", "unpackModelData", "eulerYXZToAxisAngle"))
ADOPTED["gnm-sec3"]["entry"] = lambda original: _gnm_widget_entry(
    original, "global.GNMSec3Widget", "GNMSec3Widget",
    ("mount", "PARTS_SPEC"),
    classic_root="(typeof window !== 'undefined' ? window : this)")


def adopted_entry(provider, original):
    """Use a static entry, project a verified source or replace a pinned IIFE's exact global export.

    Fail closed if the upstream build footer changes. Do not evaluate source,
    replace arbitrary occurrences, or add a Mermaid parser.
    """
    if callable(provider["entry"]):
        return provider["entry"](original)
    if "iife_footer" not in provider:
        return provider["entry"]
    source, sep, tail = original.read_text(encoding="utf-8").rpartition(provider["iife_footer"])
    if not sep or not re.fullmatch(r"\s*(?://[#@] sourceMappingURL=[^\r\n]+)?\s*", tail):
        raise ValueError("upstream IIFE footer changed")
    return source.rstrip() + "\n" + provider["entry"]


def build_adopted(name, out, adopt_root, adopt_tool):
    """Convert a verified upstream browser distribution into one closed ESM (a native one as is, a folder one as its files)."""
    provider = ADOPTED[name]
    adopt_root, adopt_tool = Path(adopt_root).resolve(), Path(adopt_tool).resolve()
    sources = adopted_sources(name, json.loads((adopt_root / "js.lock.json").read_text(encoding="utf-8")))
    _cli.run_command(_cli.Command([sys.executable, "-S", str(adopt_tool),
                                  "--root", str(adopt_root), "check"]),
                     timeout=120, check=True)
    verify_original_blobs(name, adopt_root, sources)
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    target = out / provider["output"]
    license_text = (adopt_root / sources[f"{name}-license"]["destination"]).read_bytes()
    for key in provider.get("notices", ()):
        license_text += b"\n\n" + (adopt_root / sources[key]["destination"]).read_bytes()
    (out / f"{name}.LICENSE.txt").write_bytes(license_text)
    if provider.get("folder"):    # 🎸 files (not a module) in out/<output>/, each measured in the receipt
        folder = out / provider["output"]
        folder.mkdir(exist_ok=True)
        files = {}
        for key, row in sources.items():
            if key != f"{name}-license":
                data = (adopt_root / row["destination"]).read_bytes()
                kept = Path(*Path(row["destination"]).parts[2:])    # below assets/<folder>/: upstream's layout where it matters
                (folder / kept).parent.mkdir(parents=True, exist_ok=True)
                (folder / kept).write_bytes(data)
                files[kept.as_posix()] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        for kept, (url, size, sha256) in provider.get("models", {}).items():
            data = (adopt_root / "assets" / name / kept).read_bytes()
            if (len(data), hashlib.sha256(data).hexdigest()) != (size, sha256):
                raise ValueError(f"{name} model differs from its pin: {kept}")
            (folder / kept).write_bytes(data)
            files[kept] = {"bytes": size, "sha256": sha256, "url": url}
        return _write_report(out / f"{name}.build.json", {
            "schema": f"makimono-{name}-build/1", "folder": provider["output"], "files": files,
            "sources": sources, "git_blobs": provider["git_blobs"]})
    if provider.get("native"):
        data = (adopt_root / sources[name]["destination"]).read_bytes()
        target.write_bytes(data)
        module = {"bytes": len(data), "gzip_bytes": len(gzip.compress(data, mtime=0)),
                  "sha256": hashlib.sha256(data).hexdigest()}
        return _write_report(out / f"{name}.build.json", {
            "schema": f"makimono-{name}-build/1", "native": True, "module": module,
            "sources": sources, **({"git_blobs": provider["git_blobs"]} if "git_blobs" in provider else {})})
    original_path = adopt_root / sources[name]["destination"]
    if "stage" in provider:
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            entry = provider["stage"](adopt_root / "assets" / name, work)
            inputs = _bundle(entry, target, cwd=work, exports=provider["exports"])
    else:
        inputs = _bundle(adopted_entry(provider, original_path), target, cwd=adopt_root,
                         exports=provider["exports"], absent=provider.get("absent"))
    if provider.get("bundled_licenses"):
        bundled = out / f"{name}.bundled-licenses.txt"
        _bundled_licenses(inputs, bundled)
        license_path = out / f"{name}.LICENSE.txt"
        license_path.write_bytes(license_path.read_bytes() + b"\n\n" + bundled.read_bytes())
        bundled.unlink()
    node, (bundle, original) = _measure(target, adopt_root / sources[name]["destination"])
    report = {
        "schema": f"makimono-{name}-build/1", "node": node,
        "esbuild": json.loads((HERE / "package.json").read_text())["devDependencies"]["esbuild"],
        "exports": list(provider["exports"]), "bundle": bundle, "original": original,
        "sources": sources, "lock_sha256": hashlib.sha256((HERE / "package-lock.json").read_bytes()).hexdigest(),
    }
    if "git_blobs" in provider:
        report["git_blobs"] = provider["git_blobs"]
    return _write_report(out / f"{name}.build.json", report)


def _receipt_cost(name, out):
    """Read the existing build receipt as reported bytes, without building or fetching."""
    stem = "tone-studio" if name == "tone" else name
    path = Path(out) / f"{stem}.build.json"
    if not path.is_file():
        return None
    receipt = json.loads(path.read_text(encoding="utf-8"))
    schema = "pswb-audio-build/1" if name == "tone" else f"makimono-{name}-build/1"
    if not isinstance(receipt, dict) or receipt.get("schema") != schema:
        raise ValueError("build receipt schema mismatch")
    if name in ADOPTED and ADOPTED[name].get("folder"):
        rows = list(receipt["files"].values())
    else:
        field = "subset" if name == "tone" else ("module" if name == "webgpu" or ADOPTED.get(name, {}).get("native") else "bundle")
        rows = [receipt[field]]
    if not rows:
        raise ValueError("empty build receipt")
    for row in rows:
        if (not isinstance(row, dict) or type(row.get("bytes")) is not int or row["bytes"] < 0
                or not isinstance(row.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", row["sha256"])):
            raise ValueError("invalid build receipt byte count or SHA-256")
        if "gzip_bytes" in row and (type(row["gzip_bytes"]) is not int or row["gzip_bytes"] < 0):
            raise ValueError("invalid build receipt gzip byte count")
    return {
        "receipt": path.name,
        "raw_bytes": sum(row["bytes"] for row in rows),
        "gzip_bytes": sum(row["gzip_bytes"] for row in rows) if all("gzip_bytes" in row for row in rows) else None,
    }


# Source identities for the quadruped research scroll; plans never acquire or run code.
_QUADRUPED_PROVIDERS = {
    'opencat': {
        'repository': 'PetoiCamp/OpenCat-Quadruped-Robot',
        'commit': 'f4283c6bf7f8d2c0d8b50e1c434a334904f8db94',
        'code_license': 'MIT',
        'scope': 'hardware-reference',
        'note': 'Legacy NyBoard firmware; current ESP32 project is distinct.',
        "files": {
            'LICENSE': '10a746b35e55d58115d5d504f2915e639b97f8f5',
            'README.md': '4046cd8e0a65f2f625e127c1d6fd9db7b900d28c',
        },
    },
    'stanford-doggo': {
        'repository': 'Nate711/StanfordDoggoProject',
        'commit': 'ce5716b5941739a006ec604669bca5676f265dc1',
        'code_license': 'MIT',
        'scope': 'hardware-reference',
        'note': 'End-of-life design and firmware; historical reference.',
        "files": {
            'LICENSE': 'ed1b013cbbd044a025d9fa1110167d512eeea1f1',
            'README.md': 'ea5b9ba7d632654fc0c3fe755ba67f745e78057b',
        },
    },
    'mini-pupper': {
        'repository': 'mangdangroboticsclub/mini-pupper-ros',
        'commit': 'c3ad28ce3b368fce8c9eb11dca203332bc753a83',
        'code_license': 'Apache-2.0',
        'scope': 'simulation-candidate',
        'note': 'ROS 2 description package; separately provisioned simulation and asset rights.',
        "files": {
            'LICENSE': '261eeb9e9f8b2b4b0d119366dda99c6fd7d35c64',
            'README.md': 'b274f0a0c8269dd8f19f8e7836a33d96e1f3b65e',
            'mini_pupper_description/package.xml': 'f15f794ef4970d89eae0993cb58a58e9454ae70e',
        },
    },
    'spotmicro': {
        'repository': 'mike4192/spotMicro',
        'commit': '2bbaabcea1cbe06931385726dfeac858cdd2c3b1',
        'code_license': 'MIT',
        'scope': 'simulation-candidate',
        'note': 'ROS-based robot description and visualization; runtime unverified.',
        "files": {
            'LICENSE': '8ef4fa971109be35b2f8ab2c9683fb20370b3a96',
            'README.md': 'b4f846d3e6fb4a27097977d01b41fb1cbdea8ca8',
        },
    },
    'open-quadruped': {
        'repository': 'adham-elarabawy/open-quadruped',
        'commit': 'b0ab4fa599f94460828bf3aa4514240ae917ed38',
        'code_license': 'MIT',
        'scope': 'simulation-candidate',
        'note': 'Geometry and kinematics research; upstream visualization is noted as incomplete.',
        "files": {
            'LICENSE': '4c5084f372397da989cd992a313fb20a58758044',
            'README.md': '08d335945e806fb608365c15e651ff4fa499626e',
        },
    },
    'mjbots-quad': {
        'repository': 'mjbots/quad',
        'commit': '8ce3bc4ae14e033fea38d88b6a1f46c349e871d6',
        'code_license': 'Apache-2.0',
        'scope': 'simulation-candidate',
        'note': 'Separate C++ simulator; hardware and firmware excluded.',
        "files": {
            'LICENSE': '7c6a245ece1a0f9fd893bc01d3c62c8db56731ec',
            'README.md': '3fb3ee6200e3ad49682dfda8541fa41b6c34e53c',
            'simulator/BUILD': '4fcb4aaea889fc6d6201cf0abb6d31c65951dad7',
        },
    },
    'cheetah-software': {
        'repository': 'mit-biomimetics/Cheetah-Software',
        'commit': 'c71c5a138d3e418cc833e94e25357ceea8955daa',
        'code_license': 'MIT',
        'scope': 'simulation-candidate',
        'note': 'Separate C++/Qt simulator and common dynamics library.',
        "files": {
            'LICENSE': '452df8e720506f701e3d79cf718942016e2fe192',
            'README.md': '5e63e03172e222f5b45592fe767c687b88317aed',
            'sim/CMakeLists.txt': 'a7f6ad59b2de908701bdf8e1d48968b424001a49',
        },
    },
    'champ': {
        'repository': 'chvmp/champ',
        'commit': '7f7d91724dc9cae43d5c3868821f4f8b79877d1a',
        'code_license': 'BSD-3-Clause',
        'scope': 'simulation-candidate',
        'note': 'Gazebo/ROS simulation reference; no deployment.',
        "files": {
            'LICENSE': 'f2ec3d4857d0aec6fc3377ce400f7793c6da8e59',
            'README.md': '4046faa9ffd87246280ec53480a678f4d7f438fc',
        },
    },
    'spot-sdk': {
        'repository': 'boston-dynamics/spot-sdk',
        'commit': '04537ddafe0641d1751af3eb9e76cb785fc18594',
        'code_license': 'LicenseRef-Boston-Dynamics-SDK-20191101',
        'scope': 'reference-only',
        'note': 'Custom SDK terms; not cleared for adoption.',
        "files": {
            'LICENSE': '985a29712eacb221a8706a8eb63ec1bf38d91eaf',
            'README.md': 'c6bc50d17ff5bb3c2d2412b3d243d8a266a09c68',
        },
    },
    'go2-ros2-sdk': {
        'repository': 'abizovnuralem/go2_ros2_sdk',
        'commit': 'b440609591a249e7bdd4bbc88e056a3660575447',
        'code_license': 'BSD-2-Clause',
        'scope': 'hardware-reference',
        'note': 'Unofficial ROS 2 SDK; device connectivity excluded.',
        "files": {
            'LICENSE': 'b1bf4ad01dc1fc1385d43b91acc920f792b22e0b',
            'README.md': 'bef3af4946a56dfbfd5f6dab655259967b8b0951',
        },
    },
    'unitree-mujoco': {
        'repository': 'unitreerobotics/unitree_mujoco',
        'commit': '1eb6642e3f3fdfb7fb13a9794fd6a2dd93ea0e7d',
        'code_license': 'BSD-3-Clause',
        'scope': 'simulation-candidate',
        'note': 'MuJoCo model and scene files; native simulator not executed.',
        "files": {
            'LICENSE': '42d2e648c8881ea075a3bc386c91669290b2e386',
            'readme.md': 'c535c18f1d15c891416ac7faed11b3eb32fe62c5',
            'unitree_robots/go2/scene.xml': 'e7ad5402a9e45fbfa04ca245f3a7ab8843995b47',
            'unitree_robots/go2/go2.xml': 'd970540c8295b2614b043ae282d1804d317edc77',
        },
    },
    'spot-mini-mini': {
        'repository': 'OpenQuadruped/spot_mini_mini',
        'commit': 'c7e4905be176c63fa0e68a09c177b937e916fa60',
        'code_license': 'MIT',
        'scope': 'simulation-candidate',
        'note': 'Historical PyBullet/Gym environment; development halted.',
        "files": {
            'LICENSE': '288be80c3e8f73b8823604cee38cea5742703cca',
            'README.md': 'dd0e16682a5af6acd56cac48de8963649bcc02e8',
        },
    },
    'rex-gym': {
        'repository': 'nicrusso7/rex-gym',
        'commit': '26663048bd3c3da307714da4458b1a2a9dc81824',
        'code_license': 'Apache-2.0',
        'scope': 'simulation-candidate',
        'note': 'PyBullet/Gym and URDF; dependencies and asset terms separate.',
        "files": {
            'LICENSE': '261eeb9e9f8b2b4b0d119366dda99c6fd7d35c64',
            'README.md': '4ccc3f45533b96e1347caca2019386da89faac84',
            'rex_gym/util/pybullet_data/assets/urdf/rex.urdf': 'b4a54921b08f6373c64cbfd5cae65b42a09dea8a',
        },
    },
    'walk-these-ways': {
        'repository': 'Improbable-AI/walk-these-ways',
        'commit': '0e7236bdc81ce855cbe3d70345a7899452bdeb1c',
        'code_license': 'MIT',
        'scope': 'simulation-candidate',
        'note': 'Isaac Gym research; checkpoint and dependency terms separate.',
        "files": {
            'LICENSE': '6f5a558a0ad6a7064ce2f68fad684fa49698ee55',
            'README.md': '01b86900d22f51d6cad7d1d8b550f67c627568ed',
            'scripts/play.py': '1b01385722436370e811a7d03cf0d2aaea57b327',
            'go1_gym/envs/base/legged_robot_config.py': 'a3b22353d31d7946c9efac2612b677623e7d558a',
        },
    },
    'extreme-parkour': {
        'repository': 'chengxuxin/extreme-parkour',
        'commit': 'd2ffe27ba59a3229fad22a9fc94c38010bb1f519',
        'code_license': 'CC-BY-NC-4.0',
        'scope': 'reference-only',
        'note': 'Noncommercial project; no adoption or model acquisition.',
        "files": {
            'LICENSE': 'ea8333e976f26a1574085de6269de4da68a54b99',
            'README.md': 'd0b4e4437a51e8bdf3d25528476d3bbb2c0f098b',
        },
    },
    'rl-sar': {
        'repository': 'fan-ziqi/rl_sar',
        'commit': '376d42c9b128f963ab08579762d5a216a976ce39',
        'code_license': 'Apache-2.0',
        'scope': 'simulation-candidate',
        'note': 'Simulation research only; physical deployment excluded.',
        "files": {
            'LICENSE': 'd6da63e87835f0f96c2da2d2d93923a1bfa4e6b8',
            'README.md': '30afa4a40dc23989bfc24d03f06da6da275ece9d',
        },
    },
}


def _source_provider(name):
    """Read selected source scrolls through the existing locked TOON provider; never acquire them."""
    if name == "handcraft":
        catalog, schema = "handcraft-source.toon", "makimono-handcraft-source/1"
    elif name.startswith("robotics-"):
        catalog, schema = "robotics-sources.toon", "makimono-robotics-source/1"
    elif name.startswith("vtuber-"):
        catalog, schema = "vtuber-sources.toon", "makimono-vtuber-source/1"
    elif name.startswith(("design-", "waiting-")):
        catalog, schema = "design-sources.toon", "makimono-design-source/1"
    elif name.startswith("3d-video-"):
        catalog, schema = "3d-video-sources.toon", "makimono-3d-video-source/1"
    elif name.startswith("game-"):
        catalog, schema = "game-sources.toon", "makimono-game-source/1"
    elif name in ("metrabs", "pose-gallery", "pose-actionmesh-v2") or name.startswith("metrabs-"):
        catalog, schema = "pose-sources.toon", "makimono-pose-source/1"
    elif name.startswith("stewart-"):
        catalog, schema = "stewart-sources.toon", "makimono-stewart-source/1"
    elif name.startswith("speech-"):
        catalog, schema = "speech-sources.toon", "makimono-speech-source/1"
    else:
        return None
    read = runpy.run_path(str(ROOT / "makimonolib/vendor_support.py"))["json_structure"]()
    definition = read.parse_toon((HERE / catalog).read_bytes())
    if definition.get("schema") != schema:
        raise ValueError("unexpected source catalog schema")
    rows = definition["providers"]
    by_key = {row["key"]: row for row in rows}
    if len(by_key) != len(rows):
        raise ValueError("duplicate source provider key")
    row = by_key.get(name)
    if row is None:
        return None
    if row.get("reference_kind") == "product":
        # A documented product is not a Git source snapshot. Do not fabricate a
        # commit or let product references bypass the pinned-source identity checks.
        text_fields = ("publisher", "version_reference", "code_license", "runtime",
                       "redistribution", "note", "verification")
        fields = {"key", "reference_kind", "stage", "project", "terms_url", "official_sources",
                  "reviewed_on", "scope", "selected_files", "selected_logic", "speech",
                  "singing", "handoff", *text_fields}
        if (catalog != "speech-sources.toon" or set(row) != fields
                or row["stage"] != "audio" or row["scope"] != "metadata-reference"
                or row["selected_files"] != [] or row["selected_logic"] != []
                or row["handoff"] != "user-exported-wav-only"
                or row["speech"] not in ("documented", "unconfirmed")
                or row["singing"] not in ("documented", "conditional-editing", "unconfirmed")
                or not all(isinstance(row[field], str) and row[field].strip() for field in text_fields)
                or not isinstance(row["reviewed_on"], str)
                or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", row["reviewed_on"])
                or not isinstance(row["official_sources"], list)
                or not all(isinstance(url, str) and re.fullmatch(r"https://[^/\s@]+(?:/[^\s]*)?", url)
                           for url in (row["project"], row["terms_url"], *row["official_sources"]))):
            raise ValueError("invalid speech product reference")
        from datetime import date
        date.fromisoformat(row["reviewed_on"])
    elif "reference_kind" in row:
        raise ValueError("invalid source reference kind")
    elif (not re.fullmatch(r"[0-9a-f]{40}", row["commit"])
            or not all(re.fullmatch(r"[0-9a-f]{40}", blob) for blob in row["files"].values())
            or not set(row["selected_files"]) <= row["files"].keys()):
        raise ValueError("invalid source identity")
    selected = {key: value for key, value in row.items() if key != "key"}
    return {**selected, "policy": definition["policy"],
            "automatic_acquisition": False, "execution_verified": False}


def native_provider(name):
    """Identify opt-in native providers without importing or acquiring them."""
    if name == "musa":
        # Published product reference only. There is no reusable runtime or pinned source here.
        return {
            "project": "https://sigboost.audio/musa/",
            "publisher": "sigboost, Inc.",
            "terms_url": "https://account.sigboost.audio/musa/terms",
            "terms_revised": "2026-12-27",
            "code_license": "Proprietary product terms; separately licensed extensions and SDK",
            "scope": "metadata-reference",
            "selected_files": [],
            "automatic_acquisition": False,
            "execution_verified": False,
            "note": "Free use is not source reuse. No installer, SDK, official extensions, compatibility implementation, reverse engineering, audio, assets, model or account acquisition. General DAW workflows remain independent of this product.",
        }
    if name in _QUADRUPED_PROVIDERS:
        row = _QUADRUPED_PROVIDERS[name]
        return {**row, "files": dict(row["files"]),
                "runtime": "separate research environment; no physical deployment",
                "checkpoint_policy": "review selected assets, weights and dependencies separately",
                "automatic_acquisition": False, "execution_verified": False}
    if name == "matsynth":
        return {
            "repository": "xirtus/Mapsynth",
            "latest_reference": {
                "commit": "8b407c5f54c63415d3c180255ff3d35b8b10f9b9",
                "code_license": "MPL-2.0",
                "former_name": "Matsynth",
                "cli": "src/bin/mapsynth.rs",
                "files": {
                    "README.md": "a8bef01e66a85c315fc460b077c2d0a36f1390da",
                    "LICENSE": "ee6256cdb62a765749a71aae3abea32884301cd1",
                    "Cargo.toml": "ddd74671a798e428a538302b9b6869a60293dce0",
                    "src/lib.rs": "8a27e984ac13179b9639e45b6afa6374937fb6bb",
                    "src/material.rs": "1359e25da3416e8de16b844437327b678ca4165a",
                    "src/bin/mapsynth.rs": "43d1f63cfc5c44aff64423acc954052be496f292",
                },
                "execution_verified": False,
                "note": "Metadata only; existing historical CPU pin and CLI remain unchanged. GPU additions not adopted.",
            },
            "commit": "43de6b6ff9ce85756360b4a750c2d28e41ec39f0",
            "code_license": "MPL-2.0",
            "runtime": "separate Rust 1.95+ environment",
            "rust_crate": "matsynth",
            "exports": ["grow", "grow_raw", "flora_layers", "solid::look"],
            "cli": "src/bin/matsynth.rs",
            "files": {
                "LICENSE": "ee6256cdb62a765749a71aae3abea32884301cd1",
                "Cargo.toml": "c6b29e74a2f16d3421e44f405a5c5105b5ff2c1e",
                "Cargo.lock": "804fb52538582c0cd445b90922ea124eb465e259",
                "src/lib.rs": "0fe80479dfb42b7d1d6a0fc3e6eb09bad24ce51e",
                "src/bin/matsynth.rs": "6cdfd778459b144aef1a11f15f1241412c198e91",
                "src/solid.rs": "1f2b938eed7b71dec40184ea6efb505780977037",
                "src/material.rs": "1359e25da3416e8de16b844437327b678ca4165a",
            },
            "checkpoint_policy": "no model checkpoint for procedural generation; reference scan terms separate",
            "automatic_acquisition": False,
        }
    if name == "instantmesh":
        return {
            "repository": "TencentARC/InstantMesh",
            "commit": "08822c52fdc399b93ea00e4fa9e596344ed52ccc",
            "code_license": "Apache-2.0",
            "model_card_license": "Apache-2.0",
            "runtime": "separate Python/PyTorch/CUDA environment for reconstruction",
            "cli": "run.py",
            "geometry": "src.utils.camera_util.get_circular_camera_poses",
            "exports": ["center_looking_at_camera_pose", "spherical_camera_pose",
                        "get_circular_camera_poses", "FOV_to_intrinsics"],
            "files": {
                "LICENSE": "261eeb9e9f8b2b4b0d119366dda99c6fd7d35c64",
                "run.py": "1454253e1cdc382225b98b6282d31de3151750e5",
                "src/utils/camera_util.py": "b45a17cc0117082be3a5fffd132c57e27ad535e9",
                "src/utils/mesh_util.py": "0ec4663eeaa5c54209e08771969ec4f2a739c0b4",
            },
            "checkpoint_policy": "separately reviewed local checkpoints/backbones and dependency terms",
            "automatic_acquisition": False,
        }
    if name in ("make-it-animatable", "make-it-animatable-v2"):
        v2 = name.endswith("-v2")
        entry = "app_v2.py" if v2 else "app.py"
        return {
            "repository": "jasongzy/Make-It-Animatable",
            "commit": ("10d2f2a05452f44c9e757745e4311090810d0d55" if v2
                       else "edbe5b8ddda1cc4b45e54b8ccf383a264591de29"),
            "code_license": "MIT",
            "model_card_license": "Apache-2.0 (repository label, not per-checkpoint clearance)",
            "runtime": "separate PyTorch/Gradio/PyTorch3D/Blender environment",
            "cli": entry,
            "geometry": "util.utils.get_normalize_transform",
            "exports": ["normalize_pts", "normalize_pts_torch", "get_normalize_transform",
                        "compose_transform", "decompose_transform"],
            "files": {
                "LICENSE": "2bb375e9b82d59aa47c2682459192b9656adfbca",
                entry: ("dc0b61a4f22f6bb5ecf93ccd2a01a99365d1750a" if v2
                        else "3db1c1bdbcf849bc9501c9aca45217e56874859d"),
                "util/utils.py": ("b346ee7f234f9c59bc48e58c675880711db0ef03" if v2
                                 else "2e5736a844a4d67a73563fc17e3c4f69b1913816"),
            },
            "checkpoint_policy": "separately review selected checkpoint, backbone, Mixamo assets and export tools",
            "automatic_acquisition": False,
        }
    if name == "autohuman":
        return {'repository': 'yxuhan/AutoHuman',
         'commit': '0b10763720e6acb93f4ae9b781cc29e1b4e9651c',
         'code_license': 'GPL-3.0',
         'scope': 'reference-only',
         'runtime': 'Separate Windows UE 5.8 client and Ubuntu/WSL2 GPU server via SSH',
         'cli': 'run.py',
         'exports': ['autohuman.cli.main'],
         'paper': 'https://arxiv.org/abs/2612.21482v1',
         'project': 'https://yxuhan.github.io/AutoHuman/index.html',
         'profiles': {'standard': {'minimum_vram_gb': 24, 'minimum_ram_gb': 32, 'qwen': 'local'},
                      'low_vram': {'minimum_vram_gb': 11,
                                   'minimum_ram_gb': 16,
                                   'qwen': 'external API'}},
         'files': {'LICENSE': 'f288702d2fa16d3cdf0035b15a9fcbc552cd88e7',
                   'README.md': '8ea603a63d5e8ad7d7ac23595fc6d519cbc838d7',
                   'run.py': '45fdd3065dceadb26a82af9168260460e371bfbc',
                   'ENV_LOCAL.md': '9f32ed5c21a93cd6f5fa782235fe0bb337b9b3f8',
                   'ENV_SERVER.md': '78ce67bbaee982cf98c28cedf4b04c0ab4d710a4',
                   'ENV_SERVER_LOW_VRAM.md': 'cd150643e185ce140b26c7e89248235f6e77ec33',
                   'configs/local.example.json': '37c9597ed4cde32a6569352d2f4179cbbfe0afd0',
                   'autohuman/cli.py': '027573fc646d8c70045eae394dca86d0e9443439'},
         'checkpoint_policy': 'Separate review of UE/MetaHuman terms, model weights, upstream '
                              'components and input consent; no automatic acquisition',
         'automatic_acquisition': False,
         'execution_verified': False}
    """Identify opt-in native providers without importing or acquiring them."""
    if name == "physfauna":
        return {
            "repository": "yoharol/PhysFauna",
            "commit": "b2acc425c0f2922438a549541f4c539c6b702936",
            "code_license": "MIT",
            "weights_license": "CC-BY-NC-SA-4.0",
            "dataset_license": "CC-BY-NC-SA-4.0",
            "runtime": "separate Python/PyTorch environment",
            "python_package": "physfauna",
            "exports": ["load_model", "predict_full_clip", "keypoints_to_3d",
                        "video_to_3d", "save_prediction_npz"],
            "geometry": "physfauna.kinematics.fk_17pts",
            "cli": "scripts/infer_video.py",
            "files": {
                "LICENSE": "ea0f54823bbc003b64cc8ee42f119b0005c33562",
                "physfauna/__init__.py": "40c34154359e3eadeb5cfbe923a83ea5f8bc4893",
                "physfauna/kinematics.py": "1a5c12ab81beb084289751f5ae163f94fa036c4e",
                "physfauna/pipeline.py": "e3a4ec2d5d99e6d830db45e072f024254091f401",
                "physfauna/checkpoint.py": "7e64e14e64e96c4b9249e34fbdab06e3dde18320",
                "scripts/infer_video.py": "abec7ec9d2bc9e171bf474581690a76929fa0d4b",
            },
            "checkpoint_policy": "explicit local rights-cleared checkpoint; disable hub fallback",
            "automatic_acquisition": False,
        }
    return _source_provider(name)


def summoning_plan(name, out, *, max_bytes=None, max_joules=None, estimated_joules=None, estimate_basis=None):
    """Evaluate declared budgets; a reported bundle size is not a runtime energy measurement."""
    if max_bytes is not None and (type(max_bytes) is not int or max_bytes < 0):
        raise ValueError("max_bytes must be a nonnegative integer")
    for value in (max_joules, estimated_joules):
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))
                                  or not math.isfinite(value) or value < 0):
            raise ValueError("joules must be finite and nonnegative")
    if (estimated_joules is None) != (estimate_basis is None) or (
        estimate_basis is not None and (not isinstance(estimate_basis, str) or not estimate_basis.strip())
    ):
        raise ValueError("estimated_joules requires a nonempty estimate_basis, and vice versa")
    provider = ADOPTED.get(name)
    native = native_provider(name)
    if provider is None and name not in ("tone", "shiki", "webgpu"):
        route, note = "no-esm-recipe", ("Registered research reference; execution unverified"
                                        if native and "scope" in native else
                                        "Registered native provider; separate execution"
                                        if native else "No registered browser-module recipe")
    elif provider and provider.get("folder") and not provider.get("runtime_assets"):
        route, note = "asset-only", "Separate asset folder, not a standalone ESM"
    elif provider and provider.get("external_execution"):
        route, note = "esm-job-only", provider["external_execution"]
    elif provider and provider.get("runtime_assets"):
        route, note = "esm-plus-assets", provider["runtime_assets"]
    else:
        route, note = "esm", ("Optional recordings not included" if name == "tone" else
                              "Missing adapter leaves WebGL, Canvas, or text" if name == "webgpu" else None)
    size = _receipt_cost(name, out) if route != "no-esm-recipe" else None
    reasons = []
    if route in ("no-esm-recipe", "asset-only"):
        decision = "no-standalone-esm"
    else:
        if route != "esm":
            reasons.append("additional-runtime-or-assets")
        if max_bytes is None:
            reasons.append("byte-budget-unspecified")
        if size is None:
            reasons.append("receipt-unavailable")
        elif max_bytes is not None and size["raw_bytes"] > max_bytes:
            reasons.append("byte-budget-exceeded")
        if max_joules is None:
            reasons.append("energy-budget-unspecified")
        if estimated_joules is None:
            reasons.append("energy-estimate-unavailable")
        elif max_joules is not None and estimated_joules > max_joules:
            reasons.append("energy-budget-exceeded")
        decision = "review" if reasons else "within-budget"
    return {
        "tool": name, "route": route, "note": note, "decision": decision, "reasons": reasons,
        "artifact": size, "estimated_joules": estimated_joules, "estimate_basis": estimate_basis,
        "budget": {"raw_bytes": max_bytes, "joules": max_joules},
        **({"native_provider": native} if native else {}),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", help="browser-module recipe: " + ", ".join(("tone", "shiki", "webgpu", *ADOPTED))
                        + "; unknown names accepted only with --plan")
    parser.add_argument("out", type=Path)
    parser.add_argument("--adopt-root", type=Path)
    parser.add_argument("--adopt-tool", type=Path)
    parser.add_argument("--plan", action="store_true", help="inspect summoning cost without acquisition or execution")
    parser.add_argument("--max-bytes", type=int, help="raw artifact byte budget for --plan")
    parser.add_argument("--max-joules", type=float, help="estimated energy budget for --plan")
    parser.add_argument("--estimated-joules", type=float, help="caller-supplied estimate, not derived from bytes")
    parser.add_argument("--estimate-basis", help="estimate source, hardware, workload and measurement scope")
    args = parser.parse_args(argv)
    budgets = (args.max_bytes, args.max_joules, args.estimated_joules, args.estimate_basis)
    if args.plan:
        if args.adopt_root is not None or args.adopt_tool is not None:
            parser.error("--plan does not acquire or use an adoption workspace")
        try:
            result = summoning_plan(args.tool, args.out, max_bytes=args.max_bytes, max_joules=args.max_joules,
                                    estimated_joules=args.estimated_joules, estimate_basis=args.estimate_basis)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            parser.error(str(exc))
        print(json.dumps(result, separators=(",", ":")))
        return
    if any(value is not None for value in budgets):
        parser.error("cost estimates and budgets require --plan")
    if args.tool not in ("tone", "shiki", "webgpu", *ADOPTED):
        parser.error(f"unknown browser-module recipe: {args.tool}")
    if args.tool in ADOPTED:
        if args.adopt_tool is None:
            parser.error(f"{args.tool} requires --adopt-tool")
        if args.adopt_root is None:
            with tempfile.TemporaryDirectory(prefix="makimono-adopt-") as directory:
                prepare_adopted(args.tool, directory, args.adopt_tool)
                result = build_adopted(args.tool, args.out, directory, args.adopt_tool)
        else:
            result = build_adopted(args.tool, args.out, args.adopt_root, args.adopt_tool)
    else:
        if args.adopt_tool is not None and args.tool != "tone":
            parser.error(f"{args.tool} does not use an adoption workspace")
        if args.adopt_root is not None and args.adopt_tool is None:
            parser.error("--adopt-root needs --adopt-tool")
        result = {"tone": build_tone, "shiki": build_shiki, "webgpu": build_webgpu}[args.tool](args.out)
        if args.adopt_tool is not None:    # 🎼 tone … and every sampled voice's recordings beside the module
            with tempfile.TemporaryDirectory(prefix="makimono-adopt-") as directory:
                result["recordings"] = list(dict.fromkeys(      # each folder a voice's baseUrl names, once
                    voice["options"]["baseUrl"][2:-1] for voice in VOICES.values() if "baseUrl" in voice["options"]))
                for folder in result["recordings"]:
                    if args.adopt_root is None:
                        prepare_adopted(folder, directory, args.adopt_tool)
                    build_adopted(folder, args.out, args.adopt_root or directory, args.adopt_tool)
    print(json.dumps(result, separators=(",", ":")))


if __name__ == "__main__":
    main()
