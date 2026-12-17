"""Adapt verified Archify sources in a disposable directory for the shared esbuild step."""
import json
import re
from pathlib import Path


def stage(root, work):
    files = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf-8"))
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
