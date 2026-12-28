"""Canonical Pyodide lifecycle with PSWB's existing generic Worker transport."""
import os, shutil, sys, tempfile
from pathlib import Path

import pytest
from pswlib import sources
from makimonolib.pyodide import python_room_source
from makimonolib.vendor_support import load_cli_args

ROOT = Path(__file__).resolve().parents[1]
CLI = load_cli_args()


def node_js(source: str):
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is required for browser protocol checks")
    with tempfile.TemporaryDirectory(prefix="makimono-pyodide-") as directory:
        target = Path(directory)
        (target / "js").mkdir()
        (target / "js/async-task.js").write_text(sources.js_source("async-task.js"), encoding="utf-8")
        (target / "js/pyodide.js").write_text(
            'import {workerClient} from "./async-task.js";\n' + python_room_source(), encoding="utf-8")
        script = target / "check.mjs"
        script.write_text(source, encoding="utf-8")
        result = CLI.run_command(CLI.Command([node, str(script)]), timeout=30, check=True)
    return result


def test_source_generation_is_standalone_and_does_not_start_an_engine():
    source = python_room_source()
    code = "import runpy,sys; sys.stdout.write(runpy.run_path(sys.argv[1])['python_room_source']())"
    result = CLI.run_command(CLI.Command([sys.executable, "-I", "-S", "-c", code,
        str(ROOT / "makimonolib/pyodide.py")]), env={**os.environ, "PATH": ""}, timeout=10, check=True)
    assert result.stdout == source
    assert "export function pythonRoom" in source
    assert "export function workerClient" not in source
    assert "export function startTask" not in source



def test_native_bytecode_restore_preserves_source_provider(tmp_path):
    """Use the existing Python loader/CCCC; checked-hash source remains authoritative."""
    import hashlib
    import importlib.util
    import py_compile

    from makimonolib._cacherecycle import BinaryCache, IntegrityError

    source = tmp_path / "source_provider.py"
    shutil.copyfile(ROOT / "makimonolib/pyodide.py", source)
    original = source.read_bytes()
    expected = python_room_source()
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]);"
        "import source_provider; sys.stdout.write(source_provider.python_room_source())"
    )

    def invoke():
        result = CLI.run_command(CLI.Command([
            sys.executable, "-I", "-S", "-B", "-c", code, str(tmp_path)
        ]), timeout=10, check=True)
        return result.stdout

    cached = source.parent / "__pycache__" / f"{source.stem}.{sys.implementation.cache_tag}.pyc"
    assert invoke() == expected
    assert not cached.exists()
    py_compile.compile(str(source), cfile=str(cached), doraise=True, optimize=0,
                       invalidation_mode=py_compile.PycInvalidationMode.CHECKED_HASH)
    assert invoke() == expected
    compiled = cached.read_bytes()
    digest = hashlib.sha256(compiled).hexdigest()
    identity = "|".join((hashlib.sha256(original).hexdigest(),
                         sys.version, sys.implementation.cache_tag,
                         importlib.util.MAGIC_NUMBER.hex(), "0",
                         "checked-hash"))
    key = hashlib.sha256(identity.encode()).hexdigest()
    cache = BinaryCache(tmp_path / "verified")
    cache[key] = compiled
    stored = (tmp_path / "verified" / (key + ".ccz")).read_bytes()
    receipt = dict(sha256=digest, size=len(compiled),
                   stored_sha256=hashlib.sha256(stored).hexdigest(),
                   stored_size=len(stored), max_stored_bytes=len(stored))
    cached.unlink()
    with pytest.raises(IntegrityError):
        cache.restore_verified(key, **{**receipt, "sha256": "0" * 64})
    assert not cached.exists()
    restored = cache.restore_verified(key, **receipt)
    assert restored == compiled
    cached.write_bytes(restored)
    assert invoke() == expected
    source.write_bytes(original + b"\n_PYTHON_ROOM_SOURCE += '\\n// changed source'\n")
    # A trusted cache from the previous source cannot override edited source.
    assert invoke() == expected + "\n// changed source"
    assert cached.read_bytes() == compiled  # -B prevented any replacement.

def test_python_room_recovery_releases_worker_and_abort_listeners():
    node_js("""
import assert from "node:assert/strict";
import {getEventListeners} from "node:events";
import {pythonRoom} from "./js/pyodide.js";

const workers = [], urls = new Set(), timers = new Set(), signals = [], lost = [];
const nativeSetTimeout = globalThis.setTimeout, nativeClearTimeout = globalThis.clearTimeout;
const NativeAbortController = globalThis.AbortController;
globalThis.setTimeout = (callback, delay) => {
  const id = nativeSetTimeout(() => { timers.delete(id); callback(); }, delay);
  timers.add(id); return id;
};
globalThis.clearTimeout = id => { timers.delete(id); nativeClearTimeout(id); };
globalThis.AbortController = class extends NativeAbortController {
  constructor() { super(); signals.push(this.signal); }
};
globalThis.location = {href: "https://lab.test/"};
let nextURL = 0, fault;
URL.createObjectURL = () => { const url = "blob:room/" + ++nextURL; urls.add(url); return url; };
URL.revokeObjectURL = url => urls.delete(url);
class Worker extends EventTarget {
  terminated = 0;
  constructor() { super(); this.fault = fault; workers.push(this); }
  postMessage([id, name]) {
    if (name === "hang" || (name === "boot" && this.fault === "boot-timeout")) return;
    const error = name === "boot" && this.fault === "boot-error" ? "boot failed" : null;
    queueMicrotask(() => this.dispatchEvent(new MessageEvent("message", {
      data: [id, error, name === "boot" ? {python: "3.test"} : "answer"],
    })));
  }
  terminate() { this.terminated++; }
}
const room = pythonRoom({runtime: "runtime/", sources: "sources.json", module: "lab", Worker,
                         bootMs: 5, onLost: error => lost.push(error)});
for (let cycle = 0; cycle < 4; cycle++) {
  for (fault of ["close", "error", "messageerror", "timeout", "boot-error", "boot-timeout"]) {
    const previousLost = lost.length, previousWorkers = workers.length;
    if (fault.startsWith("boot-")) {
      await assert.rejects(room.boot(), fault === "boot-error" ? /boot failed/ : {name: "TimeoutError"});
    } else {
      await room.boot();
      assert.equal(await room.call("echo"), "answer");
      if (fault === "timeout") await assert.rejects(room.call("hang", [], undefined, {timeoutMs: 5}), {name: "TimeoutError"});
      else if (fault === "close") room.close();
      else workers.at(-1).dispatchEvent(new Event(fault));
    }
    room.close(); // repeated closes do not notify, terminate twice, or retain listeners
    assert.equal(room.ready, false, fault);
    assert.equal(workers.length, previousWorkers + 1, fault);
    assert.equal(lost.length, previousLost + Number(!["close", "boot-error"].includes(fault)), fault);
    await assert.rejects(room.call("after close"), /not started/);
    for (const worker of workers) {
      assert.equal(worker.terminated, 1, fault);
      for (const event of ["message", "error", "messageerror"])
        assert.equal(getEventListeners(worker, event).length, 0, fault + " must release " + event);
    }
    assert.equal(urls.size, 0, fault);
    assert.equal(timers.size, 0, fault);
    assert.ok(signals.every(signal => getEventListeners(signal, "abort").length === 0), fault);
  }
}
""")



def test_python_room_restarts_a_failed_boot_from_its_loss_callback():
    node_js("""
import assert from "node:assert/strict";
import {pythonRoom} from "./js/pyodide.js";

globalThis.location = {href: "https://lab.test/"};
for (const event of ["error", "messageerror"]) {
  const workers = [];
  let replacement, lost = 0;
  class Worker extends EventTarget {
    terminated = 0;
    constructor() { super(); workers.push(this); }
    postMessage([id, name]) {
      assert.equal(name, "boot");
      if (workers.length === 1) return;
      queueMicrotask(() => this.dispatchEvent(new MessageEvent("message", {data: [id, null, {python: "3.test"}]})));
    }
    terminate() { this.terminated++; }
  }
  const room = pythonRoom({runtime: "runtime/", sources: "sources.json", module: "lab", Worker,
    onLost() { lost++; replacement = room.boot(); }});
  const first = room.boot();
  const rejected = assert.rejects(first, /communication failed/);
  await new Promise(resolve => setImmediate(resolve));
  workers[0].dispatchEvent(new Event(event));
  assert.notStrictEqual(replacement, first, "the loss callback must start a new boot");
  assert.strictEqual(room.boot(), replacement, "concurrent retry shares the replacement boot");
  await rejected;
  assert.deepEqual(await replacement, {python: "3.test"});
  assert.equal(workers.length, 2);
  assert.equal(workers[0].terminated, 1);
  assert.equal(lost, 1);
  assert.equal(room.ready, true);
  room.close();
  assert.equal(workers[1].terminated, 1);
  assert.equal(lost, 1, "an intentional close is not a worker loss");
}
""")



def test_python_room_close_invalidates_an_unstarted_boot():
    node_js("""
import assert from "node:assert/strict";
import {pythonRoom} from "./js/pyodide.js";

let created = 0, terminated = 0;
class Worker extends EventTarget {
  constructor() { super(); created++; }
  postMessage([id, name]) {
    assert.equal(name, "boot");
    queueMicrotask(() => this.dispatchEvent(new MessageEvent("message", {data: [id, null, {python: "3.test"}]})));
  }
  terminate() { terminated++; }
}

globalThis.location = {href: "https://lab.test/"};
const room = pythonRoom({runtime: "runtime/", sources: "sources.json", module: "lab", Worker});
for (let i = 0; i < 8; i++) {
  const discarded = room.boot();
  assert.strictEqual(room.boot(), discarded);
  room.close();
  const replacement = room.boot();
  assert.notStrictEqual(replacement, discarded);
  await assert.rejects(discarded, {name: "AbortError"});
  assert.deepEqual(await replacement, {python: "3.test"});
  assert.equal(created, i + 1);
  assert.equal(room.ready, true);
  room.close();
  assert.equal(room.ready, false);
  assert.equal(terminated, created);
}
""")



def test_the_shared_python_room_boots_once_calls_with_keywords_and_starts_again_only_when_asked():
    """🐍 pythonRoom in Node with a stand-in worker: one worker however many ask; a call before boot rejects; kwargs go as the fourth
    item; a lost worker says so once (onLost) and the next boot makes a new one; close() is not a loss."""
    node_js(r"""
import assert from "node:assert/strict";
import {pythonRoom, PYTHON_ROOM} from "./js/pyodide.js";
new Function(PYTHON_ROOM);
const workers = [], urls = new Set(), lost = [];
globalThis.location = {href: "https://site.test/tools/"};
URL.createObjectURL = () => { const url = "blob:" + workers.length; urls.add(url); return url; };
URL.revokeObjectURL = url => urls.delete(url);
class Worker extends EventTarget {
  messages = []; terminated = 0;
  constructor() { super(); workers.push(this); }
  postMessage(data) { this.messages.push(data); const [id, name, args, kwargs] = data;
    if (name === "hang") return;
    const value = name === "boot" ? {python: "3.test", setup: args[3] ? args[3].join("|") : null} : JSON.stringify({args, kwargs: kwargs ?? null});
    queueMicrotask(() => this.dispatchEvent(new MessageEvent("message", {data: [id, name === "bad" ? "ValueError: no" : null, value]}))); }
  terminate() { this.terminated++; }
}
const room = pythonRoom({runtime: "https://cdn.test/py/", sources: "../bot.json", module: "bot", setup: ["configure", "https://site.test/i.json"],
                         Worker, onLost: error => lost.push(error.message)});
await assert.rejects(room.call("reply", ["hi"]), /not started/);
const [a, b] = await Promise.all([room.boot(), room.boot()]);
assert.deepEqual(a, {python: "3.test", setup: "configure|https://site.test/i.json"}); assert.equal(a, b);
assert.equal(workers.length, 1); assert.equal(urls.size, 0); assert.equal(room.ready, true);
assert.deepEqual(workers[0].messages[0].slice(1), ["boot", ["https://cdn.test/py/", ["https://site.test/bot.json"], "bot", ["configure", "https://site.test/i.json"], []]]);
await pythonRoom({runtime: "./py/", sources: "b.json", module: "m", Worker}).boot();
assert.deepEqual(workers[1].messages[0][2].slice(0, 2), ["https://site.test/tools/py/", ["https://site.test/tools/b.json"]]);   // relative: to the page
const packages = ["numpy"];                                                                    // 🧮 NumPy comes from the Pyodide distribution
await pythonRoom({runtime: "./py/", sources: "b.json", module: "m", packages, Worker}).boot();
assert.deepEqual(workers[2].messages[0][2][4], ["numpy"]); assert.notStrictEqual(workers[2].messages[0][2][4], packages);
assert.match(PYTHON_ROOM, /if \(packages\.length\) await py\.loadPackage\(packages\);/);
await pythonRoom({runtime: "./py/", sources: ["shared.json", "tool.json"], module: "m", Worker}).boot();   // 📦 several bundles, in order
assert.deepEqual(workers[3].messages[0][2][1], ["https://site.test/tools/shared.json", "https://site.test/tools/tool.json"]);
assert.match(PYTHON_ROOM, /Promise\.all\(\[sources\]\.flat\(\)\.map/);
workers.splice(1); urls.clear();
assert.deepEqual(JSON.parse(await room.call("reply", ["hi"], {place: "home"})), {args: ["hi"], kwargs: {place: "home"}});
assert.equal(workers[0].messages.at(-1).length, 4);
assert.deepEqual(JSON.parse(await room.call("reply", ["hi"])), {args: ["hi"], kwargs: null}); assert.equal(workers[0].messages.at(-1).length, 3);
await assert.rejects(room.call("bad"), /ValueError/); assert.equal(room.ready, true);      // Python refused: the room lives on
await room.boot(); assert.equal(workers.length, 1);
workers[0].dispatchEvent(new Event("messageerror"));                                        // lost between calls: said at once
assert.deepEqual(lost, ["Worker communication failed"]); assert.equal(room.ready, false); assert.equal(workers[0].terminated, 1);
await assert.rejects(room.call("reply", ["x"]), /not started/); assert.equal(workers.length, 1);   // a call never starts it again
await room.boot(); assert.equal(workers.length, 2); assert.equal(room.ready, true);
await assert.rejects(room.call("hang", [], undefined, {timeoutMs: 5}), /timed out/);        // past its deadline: lost, once
assert.equal(lost.length, 2); assert.equal(workers[1].terminated, 1);
await room.boot(); room.close(); assert.equal(lost.length, 2); assert.equal(workers[2].terminated, 1); assert.equal(room.ready, false);
""")


def test_python_room_rejects_empty_or_invalid_source_lists_before_starting_worker():
    node_js(r"""
import assert from "node:assert/strict";
import {pythonRoom} from "./js/pyodide.js";
let workers = 0;
class Worker extends EventTarget { constructor() { super(); workers++; } }
globalThis.location = {href: "https://site.test/tools/"};
for (const sources of [undefined, null, 3, "", "  ", [], ["valid.json", ""],
                       ["valid.json", null], [["nested.json"]], Array(1)]) {
  const room = pythonRoom({runtime: "./py/", sources, module: "calc", Worker});
  await assert.rejects(room.boot(), /one or more nonempty source URLs/);
  assert.equal(room.ready, false);
  await assert.rejects(room.boot(), /one or more nonempty source URLs/);
}
assert.equal(workers, 0);
""")


def test_python_room_worker_installs_bundles_in_declared_order_and_rejects_failed_fetches():
    node_js(r"""
import assert from "node:assert/strict";
import {PYTHON_ROOM} from "./js/pyodide.js";

// Execute the actual emitted worker, substituting only Pyodide and transport.
// The runtime is a local data module; no test URL is fetched over the network.
const runtime = "data:text/javascript,export const loadPyodide=()=>globalThis.fixturePyodide;//";
globalThis.onmessage = null;
new Function(PYTHON_ROOM)();
const source = name => "https://fixture.test/" + name;
const shared = source("shared.json"), tool = source("tool.json");
const malformed = {
  lost: {"copy/base.py": {same: "absent.py"}},
  chain: {"copy/base.py": {same: "alias.py"}, "alias.py": {same: "pkg/base.py"}},
  cycle: {"copy/base.py": {same: "alias.py"}, "alias.py": {same: "copy/base.py"}},
  self: {"copy/base.py": {same: "copy/base.py"}},
  extra: {"copy/base.py": {same: "pkg/base.py", unexpected: true}},
  nonstring: {"copy/base.py": {same: ["pkg/base.py"]}},
  inherited: {"copy/base.py": Object.create({same: "pkg/base.py"})},
  proto: JSON.parse('{"__proto__":{"ghost.py":"synthetic"},"copy/base.py":{"same":"ghost.py"}}'),
};
for (const mode of ["single", "reverse", "network", "json", "same", "forward", ...Object.keys(malformed)]) {
  const writes = [], imports = [], packages = [], responses = [], pending = new Map();
  globalThis.fixturePyodide = {
    FS: {mkdirTree() {}, writeFile(path, text) { writes.push([path, text]); }},
    loadPackage(names) { packages.push(names); },
    runPython() { return "3.test"; },
    pyimport(name) { imports.push(name); return {configure: value => value}; }
  };
  globalThis.postMessage = value => responses.push(value);
  const sources = mode === "single" ? [tool] : [shared, tool];
  let allStarted;
  const started = new Promise(resolve => { allStarted = resolve; });
  globalThis.fetch = url => new Promise((resolve, reject) => {
    pending.set(url, {resolve, reject});
    if (pending.size === sources.length) allStarted();
  });
  const boot = globalThis.onmessage({data: [1, "boot", [runtime, sources, "calc", ["configure", "kept"], ["numpy"]]]});
  await started;
  assert.deepEqual([...pending.keys()], sources);
  // ♻️ a file whose bytes repeat another's names it, in any bundle; one that names nothing fails the boot before a write
  const local = {"calc.py": "tool", ...(mode === "same" ? {"copy/base.py": {same: "pkg/base.py"}} : malformed[mode] ?? {})};
  if (mode === "network") pending.get(tool).reject(Error("fixture network failure"));
  else pending.get(tool).resolve({json: async () => {
    if (mode === "json") throw SyntaxError("fixture JSON failure");
    return local;
  }});
  if (mode !== "single") pending.get(shared).resolve({json: async () => ({
    ...(mode === "forward" ? {"copy/final.py": {same: "calc.py"}} : {}), "pkg/base.py": "base", "calc.py": "shared"})});
  await boot;
  assert.deepEqual(packages, [["numpy"]]);
  if (Object.hasOwn(malformed, mode)) {
    assert.deepEqual(writes, []);
    assert.deepEqual(imports, []);
    assert.deepEqual(responses, [[1, mode === "proto" ? "invalid room entry __proto__" : "no text for copy/base.py"]]);
  } else if (mode === "network" || mode === "json") {
    assert.deepEqual(writes, []);
    assert.deepEqual(imports, []);
    assert.deepEqual(responses, [[1, mode === "network" ? "fixture network failure" : "fixture JSON failure"]]);
  } else {
    assert.deepEqual(writes, mode === "single" ? [["/py/calc.py", "tool"]] :
      [...(mode === "forward" ? [["/py/copy/final.py", "tool"]] : []),
       ["/py/pkg/base.py", "base"], ["/py/calc.py", "tool"], ...(mode === "same" ? [["/py/copy/base.py", "base"]] : [])]);   // the tool's own calc.py replaced the shared one
    assert.deepEqual(imports, ["calc"]);
    assert.deepEqual(responses, [[1, null, {python: "3.test", setup: "kept"}]]);
  }
}
""")


def test_invoke_json_calls_public_providers_without_browser_or_adapter():
    from makimonolib.pyodide import invoke_json

    assert invoke_json("math", "dist", '{"args":[[0,0],[3,4]]}') == "5.0"
    assert invoke_json("builtins", "dict", '{"kwargs":{"x":[1,2],"name":"日本語"}}') == '{"x": [1, 2], "name": "日本語"}'
    for module, function in (("math", "_private"), ("math..other", "dist"), ("_private", "x")):
        with pytest.raises(ValueError, match="public"):
            invoke_json(module, function, "{}")
    for payload in ('[]', '{"args":{}}', '{"kwargs":[]}', '{"other":1}'):
        with pytest.raises(ValueError):
            invoke_json("math", "dist", payload)
    with pytest.raises(TypeError):
        invoke_json("math", "dist", "{}")
    with pytest.raises(ValueError):
        invoke_json("math", "log", '{"args":[0]}')
