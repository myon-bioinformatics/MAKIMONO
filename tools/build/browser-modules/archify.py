"""Adapt verified Archify sources in a disposable directory for the shared esbuild step."""
import json
import re
import runpy
from pathlib import Path


def source_pins(catalog_path=None):
    """Read the one verified native pin catalog for preparation and the actual render stage."""
    catalog_path = Path(catalog_path) if catalog_path is not None else Path(__file__).with_name("archify-pins.toon")
    read = runpy.run_path(str(Path(__file__).resolve().parents[3] / "makimonolib/vendor_support.py"))["json_structure"]()
    catalog = read.parse_toon(catalog_path.read_bytes())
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
    return groups


def stage(root, work):
    files = source_pins()["core"]
    catalogs = {}
    styles = []
    for name in files:
        path = root / name
        if name.endswith(".json"):
            catalogs[path.name] = json.loads(path.read_bytes())
        elif name.endswith(".css"):
            styles.append(path.read_text(encoding="utf-8"))
    for name in files:
        if not name.endswith(".mjs"):
            continue
        target = work / name
        target.parent.mkdir(parents=True, exist_ok=True)
        source = (root / name).read_text(encoding="utf-8")
        # Keep the synchronous compiler. The command line and HTML repair probes need Node.
        source = source.partition("\nif (sameEntry(process.argv")[0]
        source = re.sub(r"^import .* from '(?:node:.*|.*/(?:cli|check-render-output|path-semantics)\.mjs)';$", "", source, flags=re.M)
        source = source.replace("process.env.ARCHIFY_QUALITY_PROFILE", "undefined")
        if target.name == "brand-marks.mjs":
            # Exclude brand lookups, remote capture and the icon catalog.
            source = source.replace("import { BRAND_MARKS } from './generated-brand-marks.mjs';", "")
            source = source[:source.index("const MAX_HTML_BYTES")] + source[source.index("export function brandMarkFor"):]
        if target.name == "i18n.mjs":
            source = source.replace("new URL('../../locales/', import.meta.url)", json.dumps(catalogs))
            source = source.replace("JSON.parse(fs.readFileSync(fileURLToPath(new URL(file, LOCALES_DIR)), 'utf8'))", "LOCALES_DIR[file]")
        if target.name == "portable-path.mjs":
            source = source.replace("Buffer.byteLength(segment, 'utf8')", "new TextEncoder().encode(segment).length")
        if target.name == "diagnostics.mjs":
            source = source[:source.index("const readerSignal")] + source[source.index("const cardAdvice"):]
            source = source.replace("process.env.ARCHIFY_DIAGNOSTIC_FORMAT === 'json'", "false")
            source = source.replace("process.argv[2] ? path.resolve(process.argv[2]) : undefined", "undefined")
            source += """
// Only synchronous compilation is exposed. Restore nested diagnostic scopes on errors.
class AsyncLocalStorage {
  getStore() { return this.value }
  run(value, callback) {
    const previous = this.value;
    try { this.value = value; return callback() } finally { this.value = previous }
  }
}
"""
        for kind in ("Erd", "Class", "Lifecycle"):
            if target.name == f"render-{kind.lower()}.mjs":
                source += f"\nexport {{compile{kind}}};\n"
        target.write_text("// Modified by makimono for synchronous browser SVG output.\n" + source, encoding="utf-8")
    return "const css = " + json.dumps("\n".join(styles)) + ";\n" + Path(__file__).with_suffix(".mjs").read_text(encoding="utf-8")


def stage_viewer(root, work):
    """Compile the provider's viewer and Story from data only, without filesystem or git input."""
    import base64
    svg = stage(root, work)
    (work / "svg.mjs").write_text(svg + "\nexport {compile};", encoding="utf-8")

    def read(name):
        return (root / name).read_text(encoding="utf-8")

    native = read("archify/renderers/shared/cli.mjs")
    native = native[native.index("export function renderDiagramHtml"):native.index("export function writeDiagram")]
    native = """import {applyTemplate, renderCards} from './archify/renderers/shared/utils.mjs';
import {collectExplanations, collectPayloads} from './archify/renderers/shared/diagram-semantics.mjs';
""" + native
    notices = "\n\n".join(name + "\n" + read(name).rstrip() for name in ("NOTICE", "LICENSE", "LICENSE-MIT", "THIRD_PARTY_NOTICES.md"))
    notice = '<script type="application/json" id="archify-software-notices">' + json.dumps(notices).replace("<", r"\u003c") + "</script>"
    template = read("archify/assets/template.html").replace("</head>", notice + "\n</head>")
    native += "export const template = " + json.dumps(template) + ";\n"
    (work / "native.mjs").write_text(native, encoding="utf-8")
    story = root / "archify/story"
    for name in ("story-plan.mjs", "vendor/html-parser.mjs"):
        dest = work / name
        dest.parent.mkdir(exist_ok=True)
        dest.write_bytes((story / name).read_bytes())
    script = read("archify/story/tool.mjs")
    head = script[script.index("const attr="):script.index("function excerpt(")]
    head = head.replace("function read(file, parseOptions){", "function read(html){")
    head = head[:head.index("  const html=")] + "  const tree=walk(parse(html));\n" + head[head.index("  const diagrams="):]
    body = script[script.index("  if(!input||"):script.index("  const html=attach?")]
    body = body.replace("if(attach&&", "if(false&&").replace("note.excerpt=excerpt(note.code,note.anchor,facts,repoRoot)", "throw Error('Local repository excerpts are unavailable')")
    body = body.replace("path.basename(file)", "'diagram.html'").replace("createHash('sha256').update(source.html).digest('hex')", "sha256")
    body = body[:body.index("  const briefPath=")] + body[body.index("  const brandRef="):]
    body = body.replace('<a href="${esc(scriptRef)}">Story brief ↗</a>', '')
    body = body.replace("fs.readFileSync(path.join(here,'brand.svg')).toString('base64')",
                        json.dumps(base64.b64encode((story / "brand.svg").read_bytes()).decode()))
    body = re.sub(r"fs.readFileSync\(path.join\(here,'([\w.-]+)'\),'utf8'\)",
                  lambda m: json.dumps((story / m[1]).read_text(encoding="utf-8")), body)
    if re.search(r"\b(?:fs\.|path\.join|execFileSync|Buffer\.|scriptRef)", body):
        raise ValueError("Unexpected Node runtime in Archify Story")
    code = """import {compileBrief,nativeMotions,openingModes} from './story-plan.mjs';
import {parse,serializeOuter} from './vendor/html-parser.mjs';
""" + "const softwareNoticesHtml=" + json.dumps(notice) + ";\n" + head + """
export function storyFacts(html) { return factsOf(read(html)); }
export async function storyPage(html, input) {
  const source=read(html),facts=factsOf(source);
  const hash = await crypto.subtle.digest('SHA-256',new TextEncoder().encode(html));
  const sha256 = Array.from(new Uint8Array(hash), b=>b.toString(16).padStart(2,'0')).join('');
""" + body + "\nreturn storyHtml;\n}\n"
    (work / "story.mjs").write_text(code, encoding="utf-8")
    return Path(__file__).with_name("archify-viewer.mjs").read_text(encoding="utf-8")
