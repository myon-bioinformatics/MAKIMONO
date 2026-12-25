"""Canonical browser Python execution, composed without starting an engine.

MAKIMONO owns Pyodide loading, source installation and the Python room lifecycle.
The host supplies the shared ``workerClient`` binding before this module source;
PSWB owns that generic Worker transport and the DOM/UI composition. No UI or
provider package is imported here, so this source can be vendored byte-for-byte.
"""

import importlib, json

__all__ = ["python_room_source", "invoke_json"]


def invoke_json(module: str, function: str, request: str) -> str:
    """Invoke a declared public provider with JSON arguments and return JSON text.

    The embedding application chooses the module and function; untrusted input
    belongs in request.args or request.kwargs, never in the provider identity.
    No eval, execution of generated Python, or browser-only imports are needed.
    """
    def public(name):
        return isinstance(name, str) and name.isidentifier() and not name.startswith("_")
    if not isinstance(module, str) or not all(public(part) for part in module.split(".")) or not public(function):
        raise ValueError("expected public module and function names")
    payload = json.loads(request)
    if not isinstance(payload, dict) or set(payload) - {"args", "kwargs"}:
        raise ValueError("expected JSON args/kwargs object")
    args, kwargs = payload.get("args", []), payload.get("kwargs", {})
    if not isinstance(args, list) or not isinstance(kwargs, dict):
        raise ValueError("expected positional array and keyword object")
    target = getattr(importlib.import_module(module), function)
    return json.dumps(target(*args, **kwargs), ensure_ascii=False, allow_nan=False)



def python_room_source() -> str:
    """Return an ES-module body exporting PYTHON_ROOM and pythonRoom.

    Compose it after the canonical Worker transport or an import of its
    ``workerClient`` export. The returned source performs no eager network access:
    only an explicit room.boot() starts Pyodide. The caller owns runtime/source
    URLs, CSP and delivery of the reviewed source bundle.
    """
    return _PYTHON_ROOM_SOURCE


_PYTHON_ROOM_SOURCE = r"""
/** 🐍 One Pyodide room for every page that runs Python (the chat, the Python lab). A module worker loads Pyodide from ``runtime`` (the
 * folder of pyodide.mjs; it and ``sources`` may be relative to the page), loads ``packages`` from that same Pyodide distribution
 * (e.g. ["numpy"]: NumPy in a browser is Pyodide's own build, not a second bundle), writes ``sources`` (a URL, or several URLs in order, of JSON {file: text}; a package's file as folder/file; a later bundle's file replaces an earlier one;
 * a file whose bytes repeat another's is {same: that file}, in any of the bundles, and is written from its text) under /py, imports
 * ``module`` and, with ``setup`` [name, ...args], calls that once; the boot answers {python: version, setup: what it returned}. Then a
 * call is the message [n, name, args, kwargs] (kwargs: keyword arguments), its answer [n, error, value]. A function answers what a
 * worker can post (str, number, bool, None): JSON text for anything larger. */
export const PYTHON_ROOM = "(" + (() => { let mod; onmessage = async ({data: [n, name, args, kwargs]}) => { try {
  if (name !== "boot") return postMessage([n, null, kwargs ? mod[name].callKwargs(...args, kwargs) : mod[name](...args)]);
  const [runtime, sources, module, setup, packages] = args, {loadPyodide} = await import(runtime + "pyodide.mjs"), py = await loadPyodide({indexURL: runtime});
  if (packages.length) await py.loadPackage(packages);
  py.FS.mkdirTree("/py");
  const bundles = await Promise.all([sources].flat().map(async url => (await fetch(url)).json()));
  const files = Object.assign(Object.create(null), ...bundles);                     // 📦 shared first, own last; no prototype setters
  // Validate the complete manifest before writing any files. A same-file alias names a literal
  // text entry (not an inherited property, alias chain or cycle) in the final merged room.
  const entries = Object.entries(files).map(([file, held]) => {
    if (file === "__proto__") throw new TypeError("invalid room entry " + file);
    const alias = held !== null && typeof held === "object" && Object.keys(held).length === 1 &&
      Object.hasOwn(held, "same") && typeof held.same === "string" && Object.hasOwn(files, held.same);
    const text = typeof held === "string" ? held : alias ? files[held.same] : undefined;
    if (typeof text !== "string") throw new TypeError("no text for " + file);
    return [file, text];
  });
  for (const [file, text] of entries) {
    if (file.includes("/")) py.FS.mkdirTree("/py/" + file.split("/").slice(0, -1).join("/"));
    py.FS.writeFile("/py/" + file, text);
  }
  py.runPython("import sys; sys.path.insert(0, '/py')");
  mod = py.pyimport(module);
  const done = setup ? mod[setup[0]](...setup.slice(1)) : null;
  postMessage([n, null, {python: py.runPython("import sys; sys.version.split()[0]"), setup: done ?? null}]);
} catch (error) { postMessage([n, String(error?.message ?? error)]); } }; }) + ")()";

/** The page's side of PYTHON_ROOM. ``boot()`` starts the worker once (again after it was lost or closed) and answers the boot's
 * {python, setup}; ``call(name, args, kwargs)`` never starts it (it rejects until boot() has answered). ``onLost(error)``: the live
 * worker died (an error, an unreadable message, a call past its deadline) — not when the page closes it. ``ready``: booted and alive. */
export function pythonRoom({runtime, sources, module, setup = null, packages = [], Worker = globalThis.Worker, bootMs = 180000, onLost} = {}) {
  let client = null, booted = null, booting = null;
  const lose = (lost, error) => { if (lost !== client) return; client = null; booted = null; booting = null; onLost?.(error); };
  return {
    boot() {
      if (booted && client && !client.closed) return Promise.resolve(booted);
      if (booting) return booting;
      let mine = null, url;
      const stopped = () => new DOMException("Worker stopped", "AbortError");
      const attempt = Promise.resolve().then(() => {
        if (booting !== attempt) throw stopped();
        const sourceList = Array.isArray(sources) ? Array.from(sources) : [sources];
        if (!sourceList.length || sourceList.some(source => typeof source !== "string" || !source.trim())) {
          throw new TypeError("expected one or more nonempty source URLs");
        }
        url = URL.createObjectURL(new Blob([PYTHON_ROOM], {type: "text/javascript"}));
        const worker = new Worker(url, {type: "module"});
        mine = client = workerClient(worker, {onClose: error => lose(mine, error)});
        const here = (path) => new URL(path, location.href).href;    // a blob worker has no base: it gets absolute addresses
        return mine.request(["boot", [here(runtime), sourceList.map(here), module, setup, [...packages]]], {timeoutMs: bootMs}).promise;
      }).then(value => {
        if (mine !== client) throw stopped();
        booted = value;
        return value;
      }, error => {
        if (mine?.closed) lose(mine, error);
        else if (mine && mine === client) { client = null; mine.close(error); }
        throw error;
      }).finally(() => {
        if (url) URL.revokeObjectURL(url);
        if (booting === attempt) booting = null;
      });
      booting = attempt;
      return attempt;
    },
    call(name, args = [], kwargs, options) {
      const mine = client;
      if (!booted || !mine || mine.closed) return Promise.reject(new Error("🐍 not started"));
      return mine.request(kwargs ? [name, args, kwargs] : [name, args], options).promise
        .catch(error => { if (mine.closed) lose(mine, error); throw error; });
    },
    close(reason) { const mine = client; client = null; booted = null; booting = null; mine?.close(reason); },
    get ready() { return !!booted && !!client && !client.closed; },
  };
}
"""
