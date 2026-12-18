"""Python-to-Rust acceleration adapters focusing on Pattern 1 (CLI) and Pattern 4 (daemon), with Pattern 2/3 gateways."""
from __future__ import annotations

import argparse
from collections import deque
from collections.abc import Sequence
import ctypes
import hashlib
import importlib
import json
import math
import os
from pathlib import Path
import re
import selectors
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any

if __package__:
    from ._cacherecycle import BinaryCache, IntegrityError
    from .esm import _validate_json
    from .vendor_support import load_cli_args
else:  # Direct script execution: python3 -I -S makimonolib/rust_adapter.py
    _ROOT = str(Path(__file__).resolve().parents[1])
    if _ROOT not in sys.path:
        sys.path.insert(0, _ROOT)
    from makimonolib._cacherecycle import BinaryCache, IntegrityError
    from makimonolib.esm import _validate_json
    from makimonolib.vendor_support import load_cli_args

_IDENT_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")
_CRATE_RE = re.compile(r"^[a-z][a-z0-9_]*$")
_HEX_RE = re.compile(r"^(?:[0-9a-fA-F]{2})*$")

_FNV_OFFSET = 0xCBF29CE484222325
_FNV_PRIME = 0x100000001B3
_MASK64 = 0xFFFFFFFFFFFFFFFF

_MKRC_MAGIC = b"MKRC1"
_MKRC_HEADER = struct.Struct("<5sQQ")
_MKRC_MAX_RAW_BYTES = 16 * 1024 * 1024
_PIPELINE_MAX_IN_FLIGHT = 32
_CACHE_SCHEMA_TAG = "makimono-rust-worker/2"

BUILTIN_OPS: tuple[str, ...] = (
    "ping",
    "fnv1a64",
    "reversible_pack",
    "reversible_unpack",
    "jsonl_scan",
    "ngram_search",
    "batch",
)

_RUSTC_VERSIONS: dict[str, str] = {}


class RustAdapterError(RuntimeError):
    """Raised when a Rust adapter cannot satisfy a call and no fallback applies."""


def _decode_hex_strict(value: Any, label: str = "hex") -> bytes:
    if not isinstance(value, str) or not _HEX_RE.fullmatch(value):
        raise ValueError(f"{label} must be an even-length hexadecimal string")
    return bytes.fromhex(value)


def py_fnv1a64(data: bytes, rounds: int = 1) -> int:
    """Reference stdlib FNV-1a 64-bit kernel used as Python baseline and fallback."""
    if not isinstance(data, bytes):
        raise TypeError("data must be bytes")
    if type(rounds) is not int or rounds < 1:
        raise ValueError("rounds must be a positive integer")
    h = _FNV_OFFSET
    for _ in range(rounds):
        for b in data:
            h = ((h ^ b) * _FNV_PRIME) & _MASK64
    return h


def py_fnv1a64_hex(data: bytes, rounds: int = 1) -> str:
    """Return lowercase 16-char hex digest of ``py_fnv1a64`` (JSON-safe full 64 bits)."""
    return f"{py_fnv1a64(data, rounds):016x}"


def py_reversible_pack_bytes(data: bytes) -> bytes:
    """Encode ``data`` into a deterministic, FNV-1a-verified ``MKRC1`` reversible frame."""
    if not isinstance(data, bytes):
        raise TypeError("data must be bytes")
    n = len(data)
    if n > _MKRC_MAX_RAW_BYTES:
        raise ValueError(f"raw payload exceeds {_MKRC_MAX_RAW_BYTES} bytes")
    digest = py_fnv1a64(data, 1)
    out = bytearray(_MKRC_HEADER.pack(_MKRC_MAGIC, n, digest))

    def _run_len(pos: int) -> int:
        b = data[pos]
        end = min(n, pos + 130)
        k = pos + 1
        while k < end and data[k] == b:
            k += 1
        return k - pos

    i = 0
    while i < n:
        run = _run_len(i)
        if run >= 3:
            out.append(0x80 | (run - 3))
            out.append(data[i])
            i += run
        else:
            start = i
            i += 1
            while i < n and (i - start) < 128 and _run_len(i) < 3:
                i += 1
            lit_len = i - start
            out.append(lit_len - 1)
            out.extend(data[start:i])
    return bytes(out)


def py_reversible_unpack_bytes(frame: bytes) -> bytes:
    """Decode and verify a deterministic ``MKRC1`` frame back into raw bytes."""
    if not isinstance(frame, bytes):
        raise TypeError("frame must be bytes")
    if len(frame) < _MKRC_HEADER.size:
        raise ValueError("MKRC1 frame truncated")
    magic, expected_len, expected_fnv = _MKRC_HEADER.unpack_from(frame, 0)
    if magic != _MKRC_MAGIC:
        raise ValueError("invalid MKRC1 magic")
    if expected_len > _MKRC_MAX_RAW_BYTES:
        raise ValueError("MKRC1 raw length exceeds limit")
    out = bytearray()
    pos = _MKRC_HEADER.size
    frame_len = len(frame)
    while pos < frame_len:
        ctrl = frame[pos]
        pos += 1
        if ctrl & 0x80:
            if pos >= frame_len:
                raise ValueError("truncated MKRC1 run")
            run_len = (ctrl & 0x7F) + 3
            if len(out) + run_len > expected_len:
                raise ValueError("MKRC1 length overflow")
            out.extend(bytes([frame[pos]]) * run_len)
            pos += 1
        else:
            lit_len = ctrl + 1
            if pos + lit_len > frame_len:
                raise ValueError("truncated MKRC1 literal")
            if len(out) + lit_len > expected_len:
                raise ValueError("MKRC1 length overflow")
            out.extend(frame[pos : pos + lit_len])
            pos += lit_len
    if len(out) != expected_len:
        raise ValueError("MKRC1 length mismatch")
    raw = bytes(out)
    if py_fnv1a64(raw, 1) != expected_fnv:
        raise ValueError("MKRC1 checksum mismatch")
    return raw


def py_jsonl_scan(lines: Sequence[str], needles: Sequence[str] = ()) -> dict[str, Any]:
    """Reference multi-needle line scan matching Rust worker ``jsonl_scan``."""
    if not isinstance(lines, (list, tuple)) or any(not isinstance(line, str) for line in lines):
        raise ValueError("lines must be a list of strings")
    if not isinstance(needles, (list, tuple)) or any(not isinstance(needle, str) for needle in needles):
        raise ValueError("needles must be a list of strings")
    unique_needles = list(dict.fromkeys(needles))
    utf8_bytes = 0
    nonempty_count = 0
    h = _FNV_OFFSET
    matches: dict[str, list[int]] = {needle: [] for needle in unique_needles}
    for idx, line in enumerate(lines):
        raw = line.encode("utf-8")
        utf8_bytes += len(raw)
        if line.strip(" \t\r\n") != "":
            nonempty_count += 1
        if idx > 0:
            h = ((h ^ 0x0A) * _FNV_PRIME) & _MASK64
        for b in raw:
            h = ((h ^ b) * _FNV_PRIME) & _MASK64
        for needle in unique_needles:
            if needle in line:
                matches[needle].append(idx)
    return {
        "line_count": len(lines),
        "utf8_bytes": utf8_bytes,
        "nonempty_count": nonempty_count,
        "digest": f"{h:016x}",
        "matches": matches,
    }


def _intersect_sorted(left: list[int], right: list[int]) -> list[int]:
    out: list[int] = []
    i = 0
    j = 0
    while i < len(left) and j < len(right):
        a = left[i]
        b = right[j]
        if a == b:
            out.append(a)
            i += 1
            j += 1
        elif a < b:
            i += 1
        else:
            j += 1
    return out


def py_ngram_search(blocks: Sequence[str], queries: Sequence[str] = ()) -> dict[str, Any]:
    """Reference Unicode literal 2/3-gram block filter matching Rust worker ``ngram_search``."""
    if not isinstance(blocks, (list, tuple)) or any(not isinstance(b, str) for b in blocks):
        raise ValueError("blocks must be a list of strings")
    if not isinstance(queries, (list, tuple)) or any(not isinstance(q, str) for q in queries):
        raise ValueError("queries must be a list of strings")
    postings: dict[str, list[int]] = {}
    for idx, blk in enumerate(blocks):
        n_chars = len(blk)
        for n in (2, 3):
            for i in range(n_chars - n + 1):
                gram = blk[i : i + n]
                lst = postings.get(gram)
                if lst is None:
                    postings[gram] = [idx]
                elif lst[-1] != idx:
                    lst.append(idx)

    unique_queries = list(dict.fromkeys(queries))
    matches: dict[str, list[int]] = {}
    all_indices = list(range(len(blocks)))
    for q in unique_queries:
        if q == "":
            matches[q] = list(all_indices)
        elif len(q) == 1:
            matches[q] = [idx for idx, blk in enumerate(blocks) if q in blk]
        else:
            q_grams = list(
                dict.fromkeys(q[i : i + n] for n in (2, 3) for i in range(len(q) - n + 1))
            )
            lists: list[list[int]] = []
            missing = False
            for gram in q_grams:
                lst = postings.get(gram)
                if not lst:
                    missing = True
                    break
                lists.append(lst)
            if missing or not lists:
                matches[q] = []
                continue
            lists.sort(key=len)
            cand = list(lists[0])
            for lst in lists[1:]:
                cand = _intersect_sorted(cand, lst)
                if not cand:
                    break
            matches[q] = [idx for idx in cand if q in blocks[idx]]
    return {"block_count": len(blocks), "matches": matches}


def py_builtin_dispatch(op: str, payload: Any = None) -> Any:
    """Reference pure-Python implementation of every built-in Rust worker operation."""
    if not isinstance(op, str) or not op or "\0" in op:
        raise ValueError("op must be a nonempty string without NUL")
    if op == "ping":
        if payload is not None and not isinstance(payload, dict):
            raise ValueError("ping input must be null or object")
        echo = payload.get("echo") if isinstance(payload, dict) else None
        return {"ok": True, "ops": list(BUILTIN_OPS), "echo": echo}
    if op == "fnv1a64":
        if not isinstance(payload, dict) or not (set(payload) <= {"hex", "rounds"}) or "hex" not in payload:
            raise ValueError("fnv1a64 input requires {'hex': str, optional 'rounds': int}")
        raw = _decode_hex_strict(payload["hex"])
        rounds = payload.get("rounds", 1)
        if type(rounds) is not int or rounds < 1 or rounds > 0xFFFFFFFF:
            raise ValueError("rounds must be an int in 1..2^32-1")
        return py_fnv1a64_hex(raw, rounds)
    if op == "reversible_pack":
        if not isinstance(payload, dict) or set(payload) not in ({"hex"}, {"utf8"}):
            raise ValueError("reversible_pack input requires {'hex': str} or {'utf8': str}")
        if "hex" in payload:
            raw = _decode_hex_strict(payload["hex"])
        else:
            if not isinstance(payload["utf8"], str):
                raise ValueError("utf8 must be a string")
            raw = payload["utf8"].encode("utf-8")
        frame = py_reversible_pack_bytes(raw)
        return {
            "frame_hex": frame.hex(),
            "raw_bytes": len(raw),
            "packed_bytes": len(frame),
            "fnv1a64": py_fnv1a64_hex(raw, 1),
        }
    if op == "reversible_unpack":
        if (
            not isinstance(payload, dict)
            or not (set(payload) <= {"frame_hex", "as"})
            or "frame_hex" not in payload
        ):
            raise ValueError("reversible_unpack input requires {'frame_hex': str, optional 'as': 'hex'|'utf8'}")
        fmt = payload.get("as", "hex")
        if fmt not in ("hex", "utf8"):
            raise ValueError("as must be 'hex' or 'utf8'")
        frame = _decode_hex_strict(payload["frame_hex"], "frame_hex")
        raw = py_reversible_unpack_bytes(frame)
        result: dict[str, Any] = {"raw_bytes": len(raw), "fnv1a64": py_fnv1a64_hex(raw, 1)}
        if fmt == "utf8":
            try:
                result["utf8"] = raw.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValueError(f"decoded bytes are not valid UTF-8: {exc}") from exc
        else:
            result["hex"] = raw.hex()
        return result
    if op == "jsonl_scan":
        if not isinstance(payload, dict) or not (set(payload) <= {"lines", "needles"}) or "lines" not in payload:
            raise ValueError("jsonl_scan input requires {'lines': list[str], optional 'needles': list[str]}")
        return py_jsonl_scan(payload["lines"], payload.get("needles", []))
    if op == "ngram_search":
        if not isinstance(payload, dict) or not (set(payload) <= {"blocks", "queries"}) or "blocks" not in payload:
            raise ValueError("ngram_search input requires {'blocks': list[str], optional 'queries': list[str]}")
        return py_ngram_search(payload["blocks"], payload.get("queries", []))
    if op == "batch":
        if not isinstance(payload, list):
            raise ValueError("batch input must be a list of {'op', 'input'} objects")
        results: list[Any] = []
        for item in payload:
            if not isinstance(item, dict) or not (set(item) <= {"op", "input"}) or "op" not in item:
                raise ValueError("each batch item must have 'op' and optional 'input'")
            sub_op = item["op"]
            if sub_op == "batch":
                raise ValueError("nested batch is not allowed")
            results.append(py_builtin_dispatch(sub_op, item.get("input")))
        return results
    raise ValueError(f"unsupported op: {op}")


def _resolve_executable(executable: str | Path | None) -> str | None:
    if executable is None or executable == "":
        return None
    text = os.fspath(executable)
    if isinstance(executable, Path) or "/" in text or os.sep in text:
        p = Path(text)
        return os.path.abspath(text) if p.is_file() and os.access(p, os.X_OK) else None
    return shutil.which(text)


def _fallback_for_op(fallback, op: str, payload: Any) -> Any:
    if fallback is py_builtin_dispatch:
        return py_builtin_dispatch(op, payload)
    if fallback is py_fnv1a64_hex:
        if op == "fnv1a64":
            return py_builtin_dispatch(op, payload)
        if op == "batch" and isinstance(payload, list):
            out = []
            for item in payload:
                if not isinstance(item, dict) or item.get("op") != "fnv1a64":
                    raise RustAdapterError("py_fnv1a64_hex fallback only supports fnv1a64 items")
                out.append(py_builtin_dispatch("fnv1a64", item.get("input")))
            return out
        raise RustAdapterError(f"py_fnv1a64_hex fallback does not support op {op!r}")
    return fallback(op, payload)


def _compile_rustc(
    source: str | Path,
    out_path: str | Path,
    *,
    crate_type: str | None,
    strip_symbols: bool = False,
    rustc: str | None = None,
    timeout: float = 30.0,
) -> Path:
    rustc_bin = _resolve_executable(rustc or "rustc")
    if rustc_bin is None:
        raise RustAdapterError("rustc executable unavailable")
    out = Path(os.path.abspath(os.fspath(out_path)))
    out.parent.mkdir(parents=True, exist_ok=True)
    cli = load_cli_args()
    flags = ["--edition=2021", "-O"]
    if strip_symbols:
        flags.extend(["-C", "strip=symbols"])
    if crate_type:
        flags.extend(["--crate-type", crate_type])

    if isinstance(source, Path) or (isinstance(source, str) and "\n" not in source and Path(source).is_file()):
        src_path = Path(source).resolve()
        cli.run_command(
            cli.Command([rustc_bin, *flags, str(src_path), "-o", str(out)]),
            timeout=timeout,
            check=True,
        )
        return out

    with tempfile.TemporaryDirectory(prefix="makimono-rustc-") as tmp:
        src_path = Path(tmp) / "src.rs"
        src_path.write_text(str(source), encoding="utf-8")
        cli.run_command(
            cli.Command([rustc_bin, *flags, str(src_path), "-o", str(out)]),
            timeout=timeout,
            check=True,
        )
    return out


def compile_rust_binary(
    source: str | Path,
    out_path: str | Path,
    *,
    strip_symbols: bool = True,
    rustc: str | None = None,
    timeout: float = 30.0,
) -> Path:
    """Compile a Rust source file or snippet into a native executable via ``rustc``."""
    return _compile_rustc(
        source,
        out_path,
        crate_type=None,
        strip_symbols=strip_symbols,
        rustc=rustc,
        timeout=timeout,
    )


def _rustc_version(rustc_bin: str) -> str:
    cached = _RUSTC_VERSIONS.get(rustc_bin)
    if cached is not None:
        return cached
    cli = load_cli_args()
    res = cli.run_command(cli.Command([rustc_bin, "--version"]), timeout=10.0, check=True)
    ver = res.stdout.strip() or "unknown"
    _RUSTC_VERSIONS[rustc_bin] = ver
    return ver


def _default_rust_cache_dir() -> Path:
    env_dir = os.environ.get("MAKIMONO_RUST_CACHE")
    if env_dir:
        return Path(env_dir).expanduser()
    uid = getattr(os, "getuid", lambda: 0)()
    return Path(tempfile.gettempdir()) / f"makimono-rust-cache-{uid}"


def _atomic_write_executable(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="wb",
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    ) as handle:
        tmp = Path(handle.name)
        handle.write(data)
    try:
        os.chmod(tmp, 0o755)
        os.replace(tmp, path)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def ensure_rust_worker(
    source: str | Path | None = None,
    *,
    cache_dir: str | Path | None = None,
    rustc: str | None = "rustc",
    timeout: float = 30.0,
) -> dict[str, Any]:
    """Compile once or restore the content-addressed Rust worker binary via CaChereCyCle ``BinaryCache``."""
    rustc_bin = _resolve_executable(rustc)
    if rustc_bin is None:
        return {
            "path": None,
            "cache_hit": False,
            "key": None,
            "compile_ms": None,
            "rustc_version": None,
            "binary_bytes": None,
        }
    if source is None:
        src_text = _RUST_WORKER_SOURCE
    elif isinstance(source, Path) or (isinstance(source, str) and "\n" not in source and Path(source).is_file()):
        src_text = Path(source).read_text(encoding="utf-8")
    else:
        src_text = str(source)

    rustc_ver = _rustc_version(rustc_bin)
    flags_tag = "--edition=2021 -O -C strip=symbols"
    key = hashlib.sha256(
        f"{_CACHE_SCHEMA_TAG}\0{rustc_ver}\0{flags_tag}\0".encode("utf-8") + src_text.encode("utf-8")
    ).hexdigest()

    root = Path(cache_dir).expanduser() if cache_dir is not None else _default_rust_cache_dir()
    bcache = BinaryCache(root / "ccz", max_bytes=32 * 1024 * 1024)
    bin_path = root / "bin" / f"worker-{key[:16]}"

    if key in bcache:
        raw = bcache[key]  # Verifies CCZ SHA-256 and raises IntegrityError if damaged.
        expected_sha = hashlib.sha256(raw).digest()
        needs_materialize = True
        if bin_path.is_file() and os.access(bin_path, os.X_OK) and bin_path.stat().st_size == len(raw):
            if hashlib.sha256(bin_path.read_bytes()).digest() == expected_sha:
                needs_materialize = False
        if needs_materialize:
            _atomic_write_executable(bin_path, raw)
        return {
            "path": bin_path,
            "cache_hit": True,
            "key": key,
            "compile_ms": 0.0,
            "rustc_version": rustc_ver,
            "binary_bytes": len(raw),
        }

    bin_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=bin_path.parent, prefix=f".{bin_path.name}.", suffix=".build", delete=False
    ) as handle:
        tmp_out = Path(handle.name)
    tmp_out.unlink(missing_ok=True)
    try:
        t0 = time.perf_counter()
        compile_rust_binary(src_text, tmp_out, strip_symbols=True, rustc=rustc_bin, timeout=timeout)
        compile_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        raw = tmp_out.read_bytes()
        bcache[key] = raw
        os.chmod(tmp_out, 0o755)
        os.replace(tmp_out, bin_path)
    finally:
        tmp_out.unlink(missing_ok=True)
    return {
        "path": bin_path,
        "cache_hit": False,
        "key": key,
        "compile_ms": compile_ms,
        "rustc_version": rustc_ver,
        "binary_bytes": len(raw),
    }


def _validate_call_many_items(items: Sequence[tuple[str, Any]]) -> list[tuple[str, Any]]:
    if not isinstance(items, (list, tuple)):
        raise TypeError("items must be a sequence of (op, payload) pairs")
    normalized: list[tuple[str, Any]] = []
    for entry in items:
        if not isinstance(entry, tuple) or len(entry) != 2:
            raise TypeError("each batch item must be a 2-tuple (op, payload)")
        op, payload = entry
        if not isinstance(op, str) or not op or "\0" in op:
            raise ValueError("op must be a nonempty string without NUL")
        if op == "batch":
            raise ValueError("nested batch is not allowed inside call_many")
        _validate_json(payload)
        normalized.append((op, payload))
    return normalized


# ── Pattern 1 (Primary): Subprocess CLI Adapter ─────────────────────────────────────────


class RustCliAdapter:
    """One-shot Rust CLI adapter over locked ``cli_args`` stdin/stdout JSON with batch & Python fallback."""

    def __init__(
        self,
        executable: str | Path | None,
        *,
        args: tuple[str, ...] = (),
        fallback=None,
        timeout: float = 15.0,
        max_input_bytes: int = 4 * 1024 * 1024,
        max_output_bytes: int = 4 * 1024 * 1024,
    ) -> None:
        if type(max_input_bytes) is not int or max_input_bytes < 0:
            raise ValueError("max_input_bytes must be a nonnegative integer")
        if type(max_output_bytes) is not int or max_output_bytes < 0:
            raise ValueError("max_output_bytes must be a nonnegative integer")
        if type(timeout) is bool or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be finite and positive")
        if not isinstance(args, (tuple, list)) or any(not isinstance(a, str) for a in args):
            raise TypeError("args must be a tuple or list of strings")
        self._exe = _resolve_executable(executable)
        self.args = tuple(args)
        self.fallback = fallback
        self.timeout = float(timeout)
        self.max_input_bytes = max_input_bytes
        self.max_output_bytes = max_output_bytes
        self._spawns = 0
        self._calls = 0
        self._items = 0

    @property
    def available(self) -> bool:
        return self._exe is not None

    def __enter__(self) -> RustCliAdapter:
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    def close(self) -> None:
        return None

    def stats(self) -> dict[str, int]:
        return {"spawns": self._spawns, "calls": self._calls, "items": self._items}

    def ping(self, echo: Any = None) -> dict[str, Any]:
        return self.call("ping", {"echo": echo})

    def call(self, op: str, payload: Any = None) -> dict[str, Any]:
        if not isinstance(op, str) or not op or "\0" in op:
            raise ValueError("op must be a nonempty string without NUL")
        _validate_json(payload)
        raw = json.dumps(
            {"op": op, "input": payload},
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        ).encode("utf-8")
        if len(raw) > self.max_input_bytes:
            raise ValueError("Rust CLI input exceeds byte limit")
        if not self.available:
            if self.fallback is not None:
                self._calls += 1
                self._items += len(payload) if op == "batch" and isinstance(payload, list) else 1
                return {
                    "backend": "python_fallback",
                    "fallback_reason": "binary_unavailable",
                    "result": _fallback_for_op(self.fallback, op, payload),
                }
            raise RustAdapterError("Rust CLI executable unavailable")
        cli = load_cli_args()
        command = cli.Command([self._exe, *self.args])
        self._spawns += 1
        self._calls += 1
        self._items += len(payload) if op == "batch" and isinstance(payload, list) else 1
        completed = cli.run_command_bytes(
            command, stdin=raw, timeout=self.timeout, max_output_bytes=self.max_output_bytes
        )
        try:
            receipt = json.loads(completed.stdout.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RustAdapterError(f"invalid Rust CLI JSON response: {exc}") from exc
        if isinstance(receipt, dict) and "error" in receipt:
            raise RustAdapterError(str(receipt["error"]))
        if not isinstance(receipt, dict) or set(receipt) != {"result"}:
            raise RustAdapterError("invalid Rust CLI result envelope")
        _validate_json(receipt["result"])
        return {"backend": "rust_cli", "fallback_reason": None, "result": receipt["result"]}

    def call_many(self, items: Sequence[tuple[str, Any]]) -> dict[str, Any]:
        """Run many operations in one CLI subprocess invocation via the ``batch`` envelope."""
        normalized = _validate_call_many_items(items)
        if not normalized:
            if self.available:
                self._calls += 1
                return {"backend": "rust_cli", "fallback_reason": None, "result": []}
            if self.fallback is not None:
                self._calls += 1
                return {"backend": "python_fallback", "fallback_reason": "binary_unavailable", "result": []}
            raise RustAdapterError("Rust CLI executable unavailable")
        batch_payload = [{"op": op, "input": payload} for op, payload in normalized]
        res = self.call("batch", batch_payload)
        out = res["result"]
        if not isinstance(out, list) or len(out) != len(normalized):
            raise RustAdapterError("invalid Rust CLI batch response length")
        return res


def call_rust_cli(
    executable: str | Path | None,
    op: str,
    payload: Any = None,
    *,
    fallback=None,
    **kwargs,
) -> dict[str, Any]:
    """Convenience one-shot call through ``RustCliAdapter``."""
    return RustCliAdapter(executable, fallback=fallback, **kwargs).call(op, payload)


# ── Pattern 4 (Primary): Persistent NDJSON Pipe Worker Adapter ──────────────────────────


class RustDaemonAdapter:
    """Persistent stdio NDJSON Rust worker with selector timeouts and windowed pipelined batching."""

    def __init__(
        self,
        executable: str | Path | None,
        *,
        args: tuple[str, ...] = ("--daemon",),
        fallback=None,
        timeout: float = 15.0,
        max_input_bytes: int = 4 * 1024 * 1024,
        max_output_bytes: int = 4 * 1024 * 1024,
    ) -> None:
        if type(max_input_bytes) is not int or max_input_bytes < 0:
            raise ValueError("max_input_bytes must be a nonnegative integer")
        if type(max_output_bytes) is not int or max_output_bytes < 0:
            raise ValueError("max_output_bytes must be a nonnegative integer")
        if type(timeout) is bool or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be finite and positive")
        if not isinstance(args, (tuple, list)) or any(not isinstance(a, str) for a in args):
            raise TypeError("args must be a tuple or list of strings")
        self._exe = _resolve_executable(executable)
        self.args = tuple(args)
        self.fallback = fallback
        self.timeout = float(timeout)
        self.max_input_bytes = max_input_bytes
        self.max_output_bytes = max_output_bytes
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[bytes] | None = None
        self._rx_buf = bytearray()
        self._seq = 0
        self._spawns = 0
        self._calls = 0
        self._items = 0

    @property
    def available(self) -> bool:
        return self._exe is not None

    def __enter__(self) -> RustDaemonAdapter:
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    def stats(self) -> dict[str, int]:
        return {"spawns": self._spawns, "calls": self._calls, "items": self._items}

    def close(self) -> None:
        with self._lock:
            self._close_unlocked()

    def _close_unlocked(self) -> None:
        proc = self._proc
        self._proc = None
        self._rx_buf.clear()
        if proc is None:
            return
        if proc.stdin is not None:
            try:
                proc.stdin.close()
            except OSError:
                pass
        try:
            proc.wait(timeout=1.0)
        except subprocess.TimeoutExpired:
            proc.terminate()
            try:
                proc.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=1.0)
        for stream in (proc.stdout, proc.stderr):
            if stream is not None:
                try:
                    stream.close()
                except OSError:
                    pass

    def _ensure_proc_unlocked(self) -> subprocess.Popen[bytes]:
        if self._proc is None or self._proc.poll() is not None:
            if self._proc is not None:
                self._close_unlocked()
            self._rx_buf.clear()
            proc = subprocess.Popen(
                [self._exe, *self.args],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=0,
            )
            if os.name == "posix":
                assert proc.stdin is not None and proc.stdout is not None
                os.set_blocking(proc.stdin.fileno(), False)
                os.set_blocking(proc.stdout.fileno(), False)
            self._proc = proc
            self._spawns += 1
        return self._proc

    def _pop_rx_line_unlocked(self) -> bytes | None:
        nl = self._rx_buf.find(b"\n")
        if nl != -1:
            if nl + 1 > self.max_output_bytes:
                self._close_unlocked()
                raise RustAdapterError("Rust daemon output exceeds byte limit")
            line = bytes(self._rx_buf[: nl + 1])
            del self._rx_buf[: nl + 1]
            return line
        if len(self._rx_buf) > self.max_output_bytes:
            self._close_unlocked()
            raise RustAdapterError("Rust daemon output exceeds byte limit")
        return None

    def _validate_receipt_line(self, raw: bytes, expected_id: int) -> Any:
        try:
            receipt = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            self._close_unlocked()
            raise RustAdapterError(f"invalid Rust daemon response: {exc}") from exc
        if not isinstance(receipt, dict):
            self._close_unlocked()
            raise RustAdapterError("invalid Rust daemon response")
        got_id = receipt.get("id")
        if "error" in receipt:
            if got_id is not None and got_id != expected_id:
                self._close_unlocked()
                raise RustAdapterError("Rust daemon response id mismatch")
            if got_id is None:
                self._close_unlocked()
            raise RustAdapterError(str(receipt["error"]))
        if got_id != expected_id or "result" not in receipt:
            self._close_unlocked()
            raise RustAdapterError("Rust daemon response id mismatch")
        _validate_json(receipt["result"])
        return receipt["result"]

    def _exchange_unlocked(self, requests: list[tuple[int, bytes]]) -> tuple[list[Any], int]:
        proc = self._ensure_proc_unlocked()
        assert proc.stdin is not None and proc.stdout is not None
        if not requests:
            return [], proc.pid

        if os.name != "posix":  # pragma: no cover - non-POSIX fallback
            results: list[Any] = []
            try:
                for req_id, line in requests:
                    proc.stdin.write(line)
                    proc.stdin.flush()
                    raw = proc.stdout.readline(self.max_output_bytes + 1)
                    if not raw:
                        self._close_unlocked()
                        raise RustAdapterError("Rust daemon exited unexpectedly")
                    if len(raw) > self.max_output_bytes or not raw.endswith(b"\n"):
                        self._close_unlocked()
                        raise RustAdapterError("Rust daemon output exceeds byte limit")
                    results.append(self._validate_receipt_line(raw, req_id))
            except OSError as exc:
                self._close_unlocked()
                raise RustAdapterError(f"Rust daemon I/O failed: {exc}") from exc
            return results, proc.pid

        stdin_fd = proc.stdin.fileno()
        stdout_fd = proc.stdout.fileno()
        deadline = time.monotonic() + self.timeout
        send_idx = 0
        send_off = 0
        in_flight: deque[int] = deque()
        results = []

        with selectors.DefaultSelector() as sel:
            sel.register(stdout_fd, selectors.EVENT_READ, data="r")
            write_registered = False
            while len(results) < len(requests):
                while (line := self._pop_rx_line_unlocked()) is not None:
                    if not in_flight:
                        self._close_unlocked()
                        raise RustAdapterError("unexpected Rust daemon output")
                    exp_id = in_flight.popleft()
                    try:
                        results.append(self._validate_receipt_line(line, exp_id))
                    except RustAdapterError:
                        # Cleanly reset stream if pipelined requests remain unconsumed.
                        if send_idx < len(requests) or in_flight:
                            self._close_unlocked()
                        raise
                    if len(results) == len(requests):
                        break
                if len(results) == len(requests):
                    break

                want_write = send_idx < len(requests) and len(in_flight) < _PIPELINE_MAX_IN_FLIGHT
                if want_write and not write_registered:
                    sel.register(stdin_fd, selectors.EVENT_WRITE, data="w")
                    write_registered = True
                elif not want_write and write_registered:
                    sel.unregister(stdin_fd)
                    write_registered = False

                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    self._close_unlocked()
                    raise RustAdapterError("Rust daemon timed out")
                events = sel.select(remaining)
                if not events:
                    self._close_unlocked()
                    raise RustAdapterError("Rust daemon timed out")

                for key, _mask in events:
                    if key.data == "w":
                        while send_idx < len(requests) and len(in_flight) < _PIPELINE_MAX_IN_FLIGHT:
                            req_id, payload_line = requests[send_idx]
                            try:
                                written = os.write(stdin_fd, memoryview(payload_line)[send_off:])
                            except BlockingIOError:
                                break
                            except OSError as exc:
                                self._close_unlocked()
                                raise RustAdapterError(f"Rust daemon write failed: {exc}") from exc
                            if written == 0:
                                self._close_unlocked()
                                raise RustAdapterError("Rust daemon closed stdin")
                            if send_off == 0:
                                in_flight.append(req_id)
                            send_off += written
                            if send_off == len(payload_line):
                                send_idx += 1
                                send_off = 0
                    elif key.data == "r":
                        while True:
                            try:
                                chunk = os.read(stdout_fd, 65536)
                            except BlockingIOError:
                                break
                            except OSError as exc:
                                self._close_unlocked()
                                raise RustAdapterError(f"Rust daemon read failed: {exc}") from exc
                            if not chunk:
                                if b"\n" not in self._rx_buf:
                                    self._close_unlocked()
                                    raise RustAdapterError("Rust daemon exited unexpectedly")
                                break
                            self._rx_buf.extend(chunk)
                            if len(self._rx_buf) > self.max_output_bytes and b"\n" not in self._rx_buf:
                                self._close_unlocked()
                                raise RustAdapterError("Rust daemon output exceeds byte limit")
                            if b"\n" in self._rx_buf:
                                break
        return results, proc.pid

    def ping(self, echo: Any = None) -> dict[str, Any]:
        return self.call("ping", {"echo": echo})

    def call(self, op: str, payload: Any = None) -> dict[str, Any]:
        if not isinstance(op, str) or not op or "\0" in op:
            raise ValueError("op must be a nonempty string without NUL")
        _validate_json(payload)
        with self._lock:
            self._seq += 1
            req_id = self._seq
            line = (
                json.dumps(
                    {"id": req_id, "op": op, "input": payload},
                    ensure_ascii=False,
                    allow_nan=False,
                    separators=(",", ":"),
                )
                + "\n"
            ).encode("utf-8")
            if len(line) > self.max_input_bytes:
                raise ValueError("Rust daemon input exceeds byte limit")
            if not self.available:
                if self.fallback is not None:
                    self._calls += 1
                    self._items += len(payload) if op == "batch" and isinstance(payload, list) else 1
                    return {
                        "backend": "python_fallback",
                        "fallback_reason": "binary_unavailable",
                        "result": _fallback_for_op(self.fallback, op, payload),
                    }
                raise RustAdapterError("Rust daemon executable unavailable")
            self._calls += 1
            self._items += len(payload) if op == "batch" and isinstance(payload, list) else 1
            results, pid = self._exchange_unlocked([(req_id, line)])
            return {
                "backend": "rust_daemon",
                "fallback_reason": None,
                "result": results[0],
                "pid": pid,
            }

    def call_many(self, items: Sequence[tuple[str, Any]]) -> dict[str, Any]:
        """Pipeline N NDJSON requests over the persistent stdio pipe using deadlock-free multiplexed I/O."""
        normalized = _validate_call_many_items(items)
        with self._lock:
            requests: list[tuple[int, bytes]] = []
            for op, payload in normalized:
                self._seq += 1
                req_id = self._seq
                line = (
                    json.dumps(
                        {"id": req_id, "op": op, "input": payload},
                        ensure_ascii=False,
                        allow_nan=False,
                        separators=(",", ":"),
                    )
                    + "\n"
                ).encode("utf-8")
                if len(line) > self.max_input_bytes:
                    raise ValueError("Rust daemon input exceeds byte limit")
                requests.append((req_id, line))

            if not self.available:
                if self.fallback is not None:
                    self._calls += 1
                    self._items += len(normalized)
                    return {
                        "backend": "python_fallback",
                        "fallback_reason": "binary_unavailable",
                        "result": [_fallback_for_op(self.fallback, op, payload) for op, payload in normalized],
                    }
                raise RustAdapterError("Rust daemon executable unavailable")

            self._calls += 1
            self._items += len(normalized)
            results, pid = self._exchange_unlocked(requests)
            return {
                "backend": "rust_daemon",
                "fallback_reason": None,
                "result": results,
                "pid": pid,
            }


def open_rust_worker(
    mode: str = "daemon",
    *,
    executable: str | Path | None = None,
    source: str | Path | None = None,
    cache_dir: str | Path | None = None,
    rustc: str | None = "rustc",
    fallback=py_builtin_dispatch,
    **kwargs,
) -> RustCliAdapter | RustDaemonAdapter:
    """Open the recommended Pattern 1 (``cli``) or Pattern 4 (``daemon``) worker with content-addressed caching."""
    if mode not in ("cli", "daemon"):
        raise ValueError("mode must be 'cli' or 'daemon'")
    resolved = executable
    if resolved is None:
        resolved = ensure_rust_worker(source, cache_dir=cache_dir, rustc=rustc)["path"]
    if mode == "cli":
        return RustCliAdapter(resolved, fallback=fallback, **kwargs)
    return RustDaemonAdapter(resolved, fallback=fallback, **kwargs)


def recommend_adapter(
    *,
    calls: int = 1,
    work_us_per_call: float = 1000.0,
    stateful: bool = False,
) -> dict[str, Any]:
    """Recommend Python vs Pattern 1 (CLI) vs Pattern 4 (daemon) based on call frequency and granularity."""
    if type(calls) is not int or calls < 1:
        raise ValueError("calls must be a positive integer")
    if type(work_us_per_call) is bool or not math.isfinite(work_us_per_call) or work_us_per_call < 0:
        raise ValueError("work_us_per_call must be finite and nonnegative")
    gateways_note = "Patterns 2 (PyO3) and 3 (ctypes) remain optional gateways only for unbatchable <50us loops."
    if calls == 1 and work_us_per_call < 5000 and not stateful:
        return {
            "recommended": "python",
            "tier": "baseline",
            "use_batch": False,
            "reason": "Single short task (<5 ms) is faster in Python than spawning a subprocess.",
            "gateways_note": gateways_note,
        }
    if calls <= 2 and work_us_per_call >= 5000 and not stateful:
        return {
            "recommended": "1_cli",
            "tier": "primary",
            "use_batch": False,
            "reason": "Few coarse calls (>=5 ms each): Pattern 1 RustCliAdapter has minimal operational overhead.",
            "gateways_note": gateways_note,
        }
    if calls * work_us_per_call < 2500 and not stateful:
        return {
            "recommended": "python",
            "tier": "baseline",
            "use_batch": False,
            "reason": "Total CPU budget is under 2.5 ms; IPC serialization outweighs Rust speedup.",
            "gateways_note": gateways_note,
        }
    return {
        "recommended": "4_daemon",
        "tier": "primary",
        "use_batch": calls > 1,
        "reason": "Repeated or fine-grained calls: Pattern 4 RustDaemonAdapter (with call_many) amortizes process startup.",
        "gateways_note": gateways_note,
    }


# ── Optional Gateways (2: PyO3, 3: ctypes — entry-points only; skipped by default) ──────


class RustPyO3Adapter:
    """In-process optional gateway for PyO3 / maturin extension modules with Python fallback."""

    def __init__(
        self,
        module_name: str,
        symbol: str = "fnv1a64_hex",
        *,
        fallback=None,
    ) -> None:
        if not isinstance(module_name, str) or not module_name or not all(
            _IDENT_RE.fullmatch(part) for part in module_name.split(".")
        ):
            raise ValueError(f"invalid Python module name: {module_name!r}")
        if not isinstance(symbol, str) or not _IDENT_RE.fullmatch(symbol):
            raise ValueError(f"invalid symbol name: {symbol!r}")
        self.module_name = module_name
        self.symbol = symbol
        self.fallback = fallback
        self._fn = None
        self._reason: str | None = None
        try:
            mod = importlib.import_module(module_name)
        except ModuleNotFoundError as exc:
            if exc.name in (module_name, module_name.split(".")[0]):
                self._reason = f"module_not_installed:{module_name}"
            else:
                raise
        else:
            fn = getattr(mod, symbol, None)
            if not callable(fn):
                raise RustAdapterError(f"PyO3 module {module_name!r} has no callable {symbol!r}")
            self._fn = fn

    @property
    def available(self) -> bool:
        return self._fn is not None

    def call(self, *args, **kwargs) -> dict[str, Any]:
        if self._fn is not None:
            return {"backend": "rust_pyo3", "fallback_reason": None, "result": self._fn(*args, **kwargs)}
        if self.fallback is not None:
            return {
                "backend": "python_fallback",
                "fallback_reason": self._reason,
                "result": self.fallback(*args, **kwargs),
            }
        raise RustAdapterError(self._reason or "PyO3 module unavailable")


def pyo3_gateway_scaffold(
    crate_name: str,
    *,
    module_name: str | None = None,
    symbol: str = "fnv1a64_hex",
) -> dict[str, str]:
    """Generate minimal ABI3 PyO3 + maturin crate files matching ``RustPyO3Adapter``."""
    if not isinstance(crate_name, str) or not _CRATE_RE.fullmatch(crate_name):
        raise ValueError(f"crate_name must match ^[a-z][a-z0-9_]*$: {crate_name!r}")
    mod_name = crate_name if module_name is None else module_name
    if not isinstance(mod_name, str) or not _CRATE_RE.fullmatch(mod_name):
        raise ValueError(f"module_name must match ^[a-z][a-z0-9_]*$: {mod_name!r}")
    if not isinstance(symbol, str) or not _IDENT_RE.fullmatch(symbol):
        raise ValueError(f"symbol must be a valid identifier: {symbol!r}")

    pyproject = (
        "[build-system]\n"
        'requires = ["maturin>=1.8,<2.0"]\n'
        'build-backend = "maturin"\n\n'
        "[project]\n"
        f'name = "{mod_name}"\n'
        'version = "0.1.0"\n'
        'requires-python = ">=3.12"\n\n'
        "[tool.maturin]\n"
        'features = ["pyo3/extension-module"]\n'
    )
    cargo = (
        "[package]\n"
        f'name = "{crate_name}"\n'
        'version = "0.1.0"\n'
        'edition = "2021"\n\n'
        "[lib]\n"
        f'name = "{mod_name}"\n'
        'crate-type = ["cdylib"]\n\n'
        "[dependencies]\n"
        'pyo3 = { version = "0.24", features = ["extension-module", "abi3-py312"] }\n'
    )
    lib_rs = (
        "use pyo3::exceptions::PyValueError;\n"
        "use pyo3::prelude::*;\n\n"
        "#[pyfunction]\n"
        "#[pyo3(signature = (data, rounds=1))]\n"
        f"fn {symbol}(py: Python<'_>, data: &[u8], rounds: u32) -> PyResult<String> {{\n"
        "    if rounds == 0 {\n"
        '        return Err(PyValueError::new_err("rounds must be a positive integer"));\n'
        "    }\n"
        "    let digest = py.allow_threads(|| {\n"
        "        let mut h: u64 = 0xcbf29ce484222325;\n"
        "        for _ in 0..rounds {\n"
        "            for &b in data {\n"
        "                h ^= b as u64;\n"
        "                h = h.wrapping_mul(0x100000001b3);\n"
        "            }\n"
        "        }\n"
        "        h\n"
        "    });\n"
        '    Ok(format!("{:016x}", digest))\n'
        "}\n\n"
        "#[pymodule]\n"
        f"fn {mod_name}(m: &Bound<'_, PyModule>) -> PyResult<()> {{\n"
        f"    m.add_function(wrap_pyfunction!({symbol}, m)?)?;\n"
        "    Ok(())\n"
        "}\n"
    )
    return {"pyproject.toml": pyproject, "Cargo.toml": cargo, "src/lib.rs": lib_rs}


def compile_rust_cdylib(
    source: str | Path,
    out_path: str | Path,
    *,
    rustc: str | None = None,
    timeout: float = 30.0,
) -> Path:
    """Compile a Rust source file or snippet into a C-ABI ``cdylib`` via ``rustc``."""
    return _compile_rustc(source, out_path, crate_type="cdylib", rustc=rustc, timeout=timeout)


class RustCtypesAdapter:
    """In-process optional ``ctypes`` gateway to a Rust ``cdylib`` with explicit C ABI bounds."""

    def __init__(
        self,
        library_path: str | Path | None,
        symbol: str = "makimono_fnv1a64",
        *,
        fallback=None,
    ) -> None:
        if not isinstance(symbol, str) or not _IDENT_RE.fullmatch(symbol):
            raise ValueError(f"invalid symbol name: {symbol!r}")
        self.symbol = symbol
        self.fallback = fallback
        self._lib = None
        self._fn = None
        self._reason: str | None = None
        if library_path is None:
            self._reason = "library_unavailable"
            return
        resolved = Path(library_path)
        if not resolved.is_file():
            self._reason = "library_unavailable"
            return
        lib = ctypes.CDLL(str(resolved.resolve()))
        fn = getattr(lib, symbol, None)
        if fn is None:
            raise RustAdapterError(f"cdylib {resolved} has no symbol {symbol!r}")
        fn.argtypes = (ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint64))
        fn.restype = ctypes.c_int32
        self._lib = lib
        self._fn = fn

    @property
    def available(self) -> bool:
        return self._fn is not None

    def call(self, data: bytes, rounds: int = 1) -> dict[str, Any]:
        if not isinstance(data, bytes):
            raise TypeError("data must be bytes")
        if type(rounds) is not int or not (1 <= rounds <= 0xFFFFFFFF):
            raise ValueError("rounds must be an int in 1..2^32-1")
        if self._fn is None:
            if self.fallback is not None:
                return {
                    "backend": "python_fallback",
                    "fallback_reason": self._reason,
                    "result": self.fallback(data, rounds),
                }
            raise RustAdapterError("Rust cdylib unavailable")
        out = ctypes.c_uint64(0)
        rc = int(self._fn(data, len(data), rounds, ctypes.byref(out)))
        if rc != 0:
            raise RustAdapterError(f"cdylib {self.symbol} failed with status {rc}")
        return {"backend": "rust_ctypes", "fallback_reason": None, "result": f"{out.value:016x}"}


# ── Dual-Mode Rust Worker Source & Optional cdylib Source ───────────────────────────────

_RUST_WORKER_SOURCE = r"""
use std::collections::{BTreeMap, HashMap};
use std::env;
use std::io::{self, BufRead, Read, Write};

const FNV_OFFSET: u64 = 0xcbf29ce484222325;
const FNV_PRIME: u64 = 0x100000001b3;
const MKRC_MAGIC: &[u8; 5] = b"MKRC1";
const MKRC_MAX_RAW_BYTES: usize = 16 * 1024 * 1024;
const BUILTIN_OPS: &[&str] = &[
    "ping",
    "fnv1a64",
    "reversible_pack",
    "reversible_unpack",
    "jsonl_scan",
    "ngram_search",
    "batch",
];

#[derive(Clone, Debug)]
enum Json {
    Null,
    Bool(bool),
    Int(i64),
    Float(f64),
    Str(String),
    Arr(Vec<Json>),
    Obj(Vec<(String, Json)>),
}

impl Json {
    fn as_obj(&self) -> Option<&[(String, Json)]> {
        match self {
            Json::Obj(m) => Some(m),
            _ => None,
        }
    }

    fn as_str(&self) -> Option<&str> {
        match self {
            Json::Str(s) => Some(s),
            _ => None,
        }
    }

    fn as_u64(&self) -> Option<u64> {
        match self {
            Json::Int(n) if *n >= 0 => Some(*n as u64),
            _ => None,
        }
    }

    fn as_arr(&self) -> Option<&[Json]> {
        match self {
            Json::Arr(a) => Some(a),
            _ => None,
        }
    }

    fn get<'a>(&'a self, key: &str) -> Option<&'a Json> {
        let entries = self.as_obj()?;
        entries.iter().rev().find(|(k, _)| k == key).map(|(_, v)| v)
    }

    fn encode(&self, out: &mut String) {
        match self {
            Json::Null => out.push_str("null"),
            Json::Bool(b) => out.push_str(if *b { "true" } else { "false" }),
            Json::Int(n) => out.push_str(&n.to_string()),
            Json::Float(x) => out.push_str(&format!("{:?}", x)),
            Json::Str(s) => encode_str(s, out),
            Json::Arr(items) => {
                out.push('[');
                for (idx, item) in items.iter().enumerate() {
                    if idx > 0 {
                        out.push(',');
                    }
                    item.encode(out);
                }
                out.push(']');
            }
            Json::Obj(entries) => {
                out.push('{');
                for (idx, (k, v)) in entries.iter().enumerate() {
                    if idx > 0 {
                        out.push(',');
                    }
                    encode_str(k, out);
                    out.push(':');
                    v.encode(out);
                }
                out.push('}');
            }
        }
    }
}

fn encode_str(s: &str, out: &mut String) {
    out.push('"');
    for ch in s.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\u{08}' => out.push_str("\\b"),
            '\u{0c}' => out.push_str("\\f"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 => {
                out.push_str(&format!("\\u{:04x}", c as u32));
            }
            c => out.push(c),
        }
    }
    out.push('"');
}

struct JsonParser<'a> {
    bytes: &'a [u8],
    pos: usize,
}

impl<'a> JsonParser<'a> {
    fn new(input: &'a str) -> Self {
        Self {
            bytes: input.as_bytes(),
            pos: 0,
        }
    }

    fn skip_ws(&mut self) {
        while self.pos < self.bytes.len() && matches!(self.bytes[self.pos], b' ' | b'\t' | b'\r' | b'\n') {
            self.pos += 1;
        }
    }

    fn parse_doc(&mut self) -> Result<Json, String> {
        let v = self.parse_value()?;
        self.skip_ws();
        if self.pos != self.bytes.len() {
            return Err("trailing characters after JSON".to_string());
        }
        Ok(v)
    }

    fn parse_value(&mut self) -> Result<Json, String> {
        self.skip_ws();
        if self.pos >= self.bytes.len() {
            return Err("unexpected end of JSON".to_string());
        }
        match self.bytes[self.pos] {
            b'n' => {
                if self.bytes[self.pos..].starts_with(b"null") {
                    self.pos += 4;
                    Ok(Json::Null)
                } else {
                    Err("invalid null literal".to_string())
                }
            }
            b't' => {
                if self.bytes[self.pos..].starts_with(b"true") {
                    self.pos += 4;
                    Ok(Json::Bool(true))
                } else {
                    Err("invalid true literal".to_string())
                }
            }
            b'f' => {
                if self.bytes[self.pos..].starts_with(b"false") {
                    self.pos += 5;
                    Ok(Json::Bool(false))
                } else {
                    Err("invalid false literal".to_string())
                }
            }
            b'"' => self.parse_string().map(Json::Str),
            b'[' => self.parse_array(),
            b'{' => self.parse_object(),
            b'-' | b'0'..=b'9' => self.parse_number(),
            _ => Err("unexpected JSON token".to_string()),
        }
    }

    fn parse_hex4(&mut self) -> Result<u16, String> {
        if self.pos + 4 > self.bytes.len() {
            return Err("truncated unicode escape".to_string());
        }
        let s = std::str::from_utf8(&self.bytes[self.pos..self.pos + 4])
            .map_err(|_| "invalid unicode escape".to_string())?;
        let val = u16::from_str_radix(s, 16).map_err(|_| "invalid unicode hex".to_string())?;
        self.pos += 4;
        Ok(val)
    }

    fn parse_string(&mut self) -> Result<String, String> {
        self.pos += 1; // opening '"'
        let mut out = String::new();
        while self.pos < self.bytes.len() {
            let b = self.bytes[self.pos];
            if b == b'"' {
                self.pos += 1;
                return Ok(out);
            }
            if b == b'\\' {
                self.pos += 1;
                if self.pos >= self.bytes.len() {
                    return Err("unterminated escape".to_string());
                }
                let esc = self.bytes[self.pos];
                self.pos += 1;
                match esc {
                    b'"' => out.push('"'),
                    b'\\' => out.push('\\'),
                    b'/' => out.push('/'),
                    b'b' => out.push('\u{08}'),
                    b'f' => out.push('\u{0c}'),
                    b'n' => out.push('\n'),
                    b'r' => out.push('\r'),
                    b't' => out.push('\t'),
                    b'u' => {
                        let code = self.parse_hex4()?;
                        if (0xD800..=0xDBFF).contains(&code) {
                            if self.pos + 2 > self.bytes.len()
                                || self.bytes[self.pos] != b'\\'
                                || self.bytes[self.pos + 1] != b'u'
                            {
                                return Err("unpaired high surrogate".to_string());
                            }
                            self.pos += 2;
                            let low = self.parse_hex4()?;
                            if !(0xDC00..=0xDFFF).contains(&low) {
                                return Err("invalid low surrogate".to_string());
                            }
                            let cp = 0x10000 + (((code as u32 - 0xD800) << 10) | (low as u32 - 0xDC00));
                            let ch = char::from_u32(cp).ok_or_else(|| "invalid code point".to_string())?;
                            out.push(ch);
                        } else if (0xDC00..=0xDFFF).contains(&code) {
                            return Err("unpaired low surrogate".to_string());
                        } else {
                            let ch = char::from_u32(code as u32)
                                .ok_or_else(|| "invalid code point".to_string())?;
                            out.push(ch);
                        }
                    }
                    _ => return Err("invalid JSON escape".to_string()),
                }
            } else if b < 0x20 {
                return Err("unescaped control character".to_string());
            } else if b < 0x80 {
                let start = self.pos;
                while self.pos < self.bytes.len() {
                    let c = self.bytes[self.pos];
                    if c >= 0x80 || c == b'"' || c == b'\\' || c < 0x20 {
                        break;
                    }
                    self.pos += 1;
                }
                let ascii = std::str::from_utf8(&self.bytes[start..self.pos])
                    .map_err(|_| "invalid utf8".to_string())?;
                out.push_str(ascii);
            } else {
                let rest = std::str::from_utf8(&self.bytes[self.pos..])
                    .map_err(|_| "invalid utf8".to_string())?;
                let ch = rest.chars().next().ok_or_else(|| "invalid utf8".to_string())?;
                out.push(ch);
                self.pos += ch.len_utf8();
            }
        }
        Err("unterminated JSON string".to_string())
    }

    fn parse_number(&mut self) -> Result<Json, String> {
        let start = self.pos;
        if self.bytes[self.pos] == b'-' {
            self.pos += 1;
        }
        if self.pos >= self.bytes.len() {
            return Err("invalid number".to_string());
        }
        if self.bytes[self.pos] == b'0' {
            self.pos += 1;
            if self.pos < self.bytes.len() && self.bytes[self.pos].is_ascii_digit() {
                return Err("leading zero in JSON number".to_string());
            }
        } else if matches!(self.bytes[self.pos], b'1'..=b'9') {
            while self.pos < self.bytes.len() && self.bytes[self.pos].is_ascii_digit() {
                self.pos += 1;
            }
        } else {
            return Err("invalid JSON number".to_string());
        }
        let mut is_float = false;
        if self.pos < self.bytes.len() && self.bytes[self.pos] == b'.' {
            is_float = true;
            self.pos += 1;
            if self.pos >= self.bytes.len() || !self.bytes[self.pos].is_ascii_digit() {
                return Err("invalid fraction in JSON number".to_string());
            }
            while self.pos < self.bytes.len() && self.bytes[self.pos].is_ascii_digit() {
                self.pos += 1;
            }
        }
        if self.pos < self.bytes.len() && matches!(self.bytes[self.pos], b'e' | b'E') {
            is_float = true;
            self.pos += 1;
            if self.pos < self.bytes.len() && matches!(self.bytes[self.pos], b'+' | b'-') {
                self.pos += 1;
            }
            if self.pos >= self.bytes.len() || !self.bytes[self.pos].is_ascii_digit() {
                return Err("invalid exponent in JSON number".to_string());
            }
            while self.pos < self.bytes.len() && self.bytes[self.pos].is_ascii_digit() {
                self.pos += 1;
            }
        }
        let slice = std::str::from_utf8(&self.bytes[start..self.pos])
            .map_err(|_| "invalid utf8 number".to_string())?;
        if !is_float {
            if let Ok(n) = slice.parse::<i64>() {
                return Ok(Json::Int(n));
            }
        }
        let f = slice.parse::<f64>().map_err(|_| "invalid float".to_string())?;
        if !f.is_finite() {
            return Err("non-finite float".to_string());
        }
        Ok(Json::Float(f))
    }

    fn parse_array(&mut self) -> Result<Json, String> {
        self.pos += 1; // '['
        let mut items = Vec::new();
        self.skip_ws();
        if self.pos < self.bytes.len() && self.bytes[self.pos] == b']' {
            self.pos += 1;
            return Ok(Json::Arr(items));
        }
        loop {
            items.push(self.parse_value()?);
            self.skip_ws();
            if self.pos >= self.bytes.len() {
                return Err("unterminated array".to_string());
            }
            match self.bytes[self.pos] {
                b',' => self.pos += 1,
                b']' => {
                    self.pos += 1;
                    return Ok(Json::Arr(items));
                }
                _ => return Err("expected ',' or ']' in array".to_string()),
            }
        }
    }

    fn parse_object(&mut self) -> Result<Json, String> {
        self.pos += 1; // '{'
        let mut entries = Vec::new();
        self.skip_ws();
        if self.pos < self.bytes.len() && self.bytes[self.pos] == b'}' {
            self.pos += 1;
            return Ok(Json::Obj(entries));
        }
        loop {
            self.skip_ws();
            if self.pos >= self.bytes.len() || self.bytes[self.pos] != b'"' {
                return Err("expected string key in object".to_string());
            }
            let key = self.parse_string()?;
            self.skip_ws();
            if self.pos >= self.bytes.len() || self.bytes[self.pos] != b':' {
                return Err("expected ':' after object key".to_string());
            }
            self.pos += 1;
            let val = self.parse_value()?;
            entries.push((key, val));
            self.skip_ws();
            if self.pos >= self.bytes.len() {
                return Err("unterminated object".to_string());
            }
            match self.bytes[self.pos] {
                b',' => self.pos += 1,
                b'}' => {
                    self.pos += 1;
                    return Ok(Json::Obj(entries));
                }
                _ => return Err("expected ',' or '}' in object".to_string()),
            }
        }
    }
}

fn fnv1a64(bytes: &[u8], rounds: u32) -> u64 {
    let mut h: u64 = FNV_OFFSET;
    for _ in 0..rounds {
        for &b in bytes {
            h ^= b as u64;
            h = h.wrapping_mul(FNV_PRIME);
        }
    }
    h
}

fn decode_hex(hex: &str) -> Result<Vec<u8>, String> {
    if hex.len() % 2 != 0 {
        return Err("odd hex length".to_string());
    }
    let mut out = Vec::with_capacity(hex.len() / 2);
    let b = hex.as_bytes();
    let mut i = 0;
    while i < b.len() {
        let hi = (b[i] as char).to_digit(16).ok_or_else(|| "invalid hex".to_string())?;
        let lo = (b[i + 1] as char).to_digit(16).ok_or_else(|| "invalid hex".to_string())?;
        out.push(((hi << 4) | lo) as u8);
        i += 2;
    }
    Ok(out)
}

fn encode_hex(bytes: &[u8]) -> String {
    const HEX: &[u8; 16] = b"0123456789abcdef";
    let mut out = String::with_capacity(bytes.len() * 2);
    for &b in bytes {
        out.push(HEX[(b >> 4) as usize] as char);
        out.push(HEX[(b & 0x0F) as usize] as char);
    }
    out
}

fn run_len_at(data: &[u8], pos: usize) -> usize {
    let b = data[pos];
    let end = (pos + 130).min(data.len());
    let mut k = pos + 1;
    while k < end && data[k] == b {
        k += 1;
    }
    k - pos
}

fn pack_mkrc1(data: &[u8]) -> Result<Vec<u8>, String> {
    if data.len() > MKRC_MAX_RAW_BYTES {
        return Err("raw payload exceeds 16 MiB limit".to_string());
    }
    let digest = fnv1a64(data, 1);
    let mut out = Vec::with_capacity(21 + data.len().min(65536));
    out.extend_from_slice(MKRC_MAGIC);
    out.extend_from_slice(&(data.len() as u64).to_le_bytes());
    out.extend_from_slice(&digest.to_le_bytes());
    let mut i = 0;
    let n = data.len();
    while i < n {
        let run = run_len_at(data, i);
        if run >= 3 {
            out.push(0x80 | ((run - 3) as u8));
            out.push(data[i]);
            i += run;
        } else {
            let start = i;
            i += 1;
            while i < n && (i - start) < 128 && run_len_at(data, i) < 3 {
                i += 1;
            }
            let lit_len = i - start;
            out.push((lit_len - 1) as u8);
            out.extend_from_slice(&data[start..i]);
        }
    }
    Ok(out)
}

fn unpack_mkrc1(frame: &[u8]) -> Result<Vec<u8>, String> {
    if frame.len() < 21 {
        return Err("MKRC1 frame truncated".to_string());
    }
    if &frame[0..5] != MKRC_MAGIC {
        return Err("invalid MKRC1 magic".to_string());
    }
    let expected_len_u64 = u64::from_le_bytes(frame[5..13].try_into().unwrap());
    let expected_fnv = u64::from_le_bytes(frame[13..21].try_into().unwrap());
    if expected_len_u64 > MKRC_MAX_RAW_BYTES as u64 {
        return Err("MKRC1 raw length exceeds limit".to_string());
    }
    let expected_len = expected_len_u64 as usize;
    let mut out = Vec::with_capacity(expected_len.min(65536));
    let mut pos = 21;
    while pos < frame.len() {
        let ctrl = frame[pos];
        pos += 1;
        if (ctrl & 0x80) != 0 {
            if pos >= frame.len() {
                return Err("truncated MKRC1 run".to_string());
            }
            let run_len = ((ctrl & 0x7F) as usize) + 3;
            if out.len() + run_len > expected_len {
                return Err("MKRC1 length overflow".to_string());
            }
            out.resize(out.len() + run_len, frame[pos]);
            pos += 1;
        } else {
            let lit_len = (ctrl as usize) + 1;
            if pos + lit_len > frame.len() {
                return Err("truncated MKRC1 literal".to_string());
            }
            if out.len() + lit_len > expected_len {
                return Err("MKRC1 length overflow".to_string());
            }
            out.extend_from_slice(&frame[pos..pos + lit_len]);
            pos += lit_len;
        }
    }
    if out.len() != expected_len {
        return Err("MKRC1 length mismatch".to_string());
    }
    if fnv1a64(&out, 1) != expected_fnv {
        return Err("MKRC1 checksum mismatch".to_string());
    }
    Ok(out)
}

fn intersect_sorted(a: &[usize], b: &[usize]) -> Vec<usize> {
    let mut out = Vec::new();
    let mut i = 0;
    let mut j = 0;
    while i < a.len() && j < b.len() {
        if a[i] == b[j] {
            out.push(a[i]);
            i += 1;
            j += 1;
        } else if a[i] < b[j] {
            i += 1;
        } else {
            j += 1;
        }
    }
    out
}

fn op_ping(input: &Json) -> Result<Json, String> {
    let echo = match input {
        Json::Null => Json::Null,
        Json::Obj(_) => input.get("echo").cloned().unwrap_or(Json::Null),
        _ => return Err("ping input must be null or object".to_string()),
    };
    let ops = BUILTIN_OPS.iter().map(|s| Json::Str((*s).to_string())).collect();
    Ok(Json::Obj(vec![
        ("ok".to_string(), Json::Bool(true)),
        ("ops".to_string(), Json::Arr(ops)),
        ("echo".to_string(), echo),
    ]))
}

fn op_fnv1a64(input: &Json) -> Result<Json, String> {
    let hex = input.get("hex").and_then(Json::as_str).ok_or_else(|| "missing hex".to_string())?;
    let rounds = match input.get("rounds") {
        None | Some(Json::Null) => 1u32,
        Some(v) => match v.as_u64() {
            Some(n) if (1..=u32::MAX as u64).contains(&n) => n as u32,
            _ => return Err("rounds must be a positive 32-bit integer".to_string()),
        },
    };
    let raw = decode_hex(hex)?;
    Ok(Json::Str(format!("{:016x}", fnv1a64(&raw, rounds))))
}

fn op_reversible_pack(input: &Json) -> Result<Json, String> {
    let entries = input.as_obj().ok_or_else(|| "reversible_pack requires object".to_string())?;
    let has_hex = entries.iter().any(|(k, _)| k == "hex");
    let has_utf8 = entries.iter().any(|(k, _)| k == "utf8");
    if has_hex == has_utf8 || entries.iter().any(|(k, _)| k != "hex" && k != "utf8") {
        return Err("reversible_pack requires {'hex': str} or {'utf8': str}".to_string());
    }
    let raw: Vec<u8> = if has_hex {
        let hex = input.get("hex").and_then(Json::as_str).ok_or_else(|| "hex must be string".to_string())?;
        decode_hex(hex)?
    } else {
        let text = input.get("utf8").and_then(Json::as_str).ok_or_else(|| "utf8 must be string".to_string())?;
        text.as_bytes().to_vec()
    };
    let frame = pack_mkrc1(&raw)?;
    Ok(Json::Obj(vec![
        ("frame_hex".to_string(), Json::Str(encode_hex(&frame))),
        ("raw_bytes".to_string(), Json::Int(raw.len() as i64)),
        ("packed_bytes".to_string(), Json::Int(frame.len() as i64)),
        ("fnv1a64".to_string(), Json::Str(format!("{:016x}", fnv1a64(&raw, 1)))),
    ]))
}

fn op_reversible_unpack(input: &Json) -> Result<Json, String> {
    let entries = input.as_obj().ok_or_else(|| "reversible_unpack requires object".to_string())?;
    if entries.iter().any(|(k, _)| k != "frame_hex" && k != "as") {
        return Err("unexpected key in reversible_unpack input".to_string());
    }
    let frame_hex = input
        .get("frame_hex")
        .and_then(Json::as_str)
        .ok_or_else(|| "missing frame_hex".to_string())?;
    let fmt = match input.get("as") {
        None | Some(Json::Null) => "hex",
        Some(v) => v.as_str().ok_or_else(|| "as must be string".to_string())?,
    };
    if fmt != "hex" && fmt != "utf8" {
        return Err("as must be 'hex' or 'utf8'".to_string());
    }
    let frame = decode_hex(frame_hex)?;
    let raw = unpack_mkrc1(&frame)?;
    let mut fields = vec![
        ("raw_bytes".to_string(), Json::Int(raw.len() as i64)),
        ("fnv1a64".to_string(), Json::Str(format!("{:016x}", fnv1a64(&raw, 1)))),
    ];
    if fmt == "utf8" {
        let s = std::str::from_utf8(&raw).map_err(|_| "decoded bytes are not valid UTF-8".to_string())?;
        fields.push(("utf8".to_string(), Json::Str(s.to_string())));
    } else {
        fields.push(("hex".to_string(), Json::Str(encode_hex(&raw))));
    }
    Ok(Json::Obj(fields))
}

fn op_jsonl_scan(input: &Json) -> Result<Json, String> {
    let entries = input.as_obj().ok_or_else(|| "jsonl_scan requires object".to_string())?;
    if entries.iter().any(|(k, _)| k != "lines" && k != "needles") {
        return Err("unexpected key in jsonl_scan input".to_string());
    }
    let lines_json = input
        .get("lines")
        .and_then(Json::as_arr)
        .ok_or_else(|| "jsonl_scan requires 'lines' array".to_string())?;
    let mut lines = Vec::with_capacity(lines_json.len());
    for item in lines_json {
        lines.push(item.as_str().ok_or_else(|| "line must be string".to_string())?);
    }
    let mut unique_needles: Vec<&str> = Vec::new();
    if let Some(needles_json) = input.get("needles") {
        let arr = needles_json.as_arr().ok_or_else(|| "needles must be array".to_string())?;
        for item in arr {
            let s = item.as_str().ok_or_else(|| "needle must be string".to_string())?;
            if !unique_needles.contains(&s) {
                unique_needles.push(s);
            }
        }
    }

    let mut utf8_bytes: usize = 0;
    let mut nonempty_count: usize = 0;
    let mut h: u64 = FNV_OFFSET;
    let mut hit_lists: Vec<Vec<usize>> = vec![Vec::new(); unique_needles.len()];

    for (idx, line) in lines.iter().enumerate() {
        let raw = line.as_bytes();
        utf8_bytes += raw.len();
        if !line.trim_matches(|c| matches!(c, ' ' | '\t' | '\r' | '\n')).is_empty() {
            nonempty_count += 1;
        }
        if idx > 0 {
            h ^= 0x0A;
            h = h.wrapping_mul(FNV_PRIME);
        }
        for &b in raw {
            h ^= b as u64;
            h = h.wrapping_mul(FNV_PRIME);
        }
        for (n_idx, needle) in unique_needles.iter().enumerate() {
            if line.contains(*needle) {
                hit_lists[n_idx].push(idx);
            }
        }
    }

    let mut match_entries = Vec::with_capacity(unique_needles.len());
    for (needle, list) in unique_needles.into_iter().zip(hit_lists.into_iter()) {
        let arr = list.into_iter().map(|i| Json::Int(i as i64)).collect();
        match_entries.push((needle.to_string(), Json::Arr(arr)));
    }

    Ok(Json::Obj(vec![
        ("line_count".to_string(), Json::Int(lines.len() as i64)),
        ("utf8_bytes".to_string(), Json::Int(utf8_bytes as i64)),
        ("nonempty_count".to_string(), Json::Int(nonempty_count as i64)),
        ("digest".to_string(), Json::Str(format!("{:016x}", h))),
        ("matches".to_string(), Json::Obj(match_entries)),
    ]))
}

fn op_ngram_search(input: &Json) -> Result<Json, String> {
    let entries = input.as_obj().ok_or_else(|| "ngram_search requires object".to_string())?;
    if entries.iter().any(|(k, _)| k != "blocks" && k != "queries") {
        return Err("unexpected key in ngram_search input".to_string());
    }
    let blocks_json = input
        .get("blocks")
        .and_then(Json::as_arr)
        .ok_or_else(|| "ngram_search requires 'blocks' array".to_string())?;
    let mut blocks: Vec<&str> = Vec::with_capacity(blocks_json.len());
    for item in blocks_json {
        blocks.push(item.as_str().ok_or_else(|| "block must be string".to_string())?);
    }
    let mut unique_queries: Vec<&str> = Vec::new();
    if let Some(queries_json) = input.get("queries") {
        let arr = queries_json.as_arr().ok_or_else(|| "queries must be array".to_string())?;
        for item in arr {
            let s = item.as_str().ok_or_else(|| "query must be string".to_string())?;
            if !unique_queries.contains(&s) {
                unique_queries.push(s);
            }
        }
    }

    let mut postings: HashMap<(char, char, Option<char>), Vec<usize>> = HashMap::new();
    for (idx, blk) in blocks.iter().enumerate() {
        let chars: Vec<char> = blk.chars().collect();
        let m = chars.len();
        if m >= 2 {
            for i in 0..=(m - 2) {
                let list = postings.entry((chars[i], chars[i + 1], None)).or_default();
                if list.last().copied() != Some(idx) {
                    list.push(idx);
                }
            }
        }
        if m >= 3 {
            for i in 0..=(m - 3) {
                let list = postings.entry((chars[i], chars[i + 1], Some(chars[i + 2]))).or_default();
                if list.last().copied() != Some(idx) {
                    list.push(idx);
                }
            }
        }
    }

    let mut match_entries = Vec::with_capacity(unique_queries.len());
    for q in unique_queries {
        let q_chars: Vec<char> = q.chars().collect();
        let hits: Vec<usize> = if q_chars.is_empty() {
            (0..blocks.len()).collect()
        } else if q_chars.len() == 1 {
            blocks
                .iter()
                .enumerate()
                .filter_map(|(idx, blk)| if blk.contains(q) { Some(idx) } else { None })
                .collect()
        } else {
            let mut q_grams: BTreeMap<(char, char, Option<char>), ()> = BTreeMap::new();
            for i in 0..=(q_chars.len() - 2) {
                q_grams.insert((q_chars[i], q_chars[i + 1], None), ());
            }
            if q_chars.len() >= 3 {
                for i in 0..=(q_chars.len() - 3) {
                    q_grams.insert((q_chars[i], q_chars[i + 1], Some(q_chars[i + 2])), ());
                }
            }
            let mut lists: Vec<&[usize]> = Vec::with_capacity(q_grams.len());
            let mut missing = false;
            for gram in q_grams.keys() {
                match postings.get(gram) {
                    Some(v) if !v.is_empty() => lists.push(v.as_slice()),
                    _ => {
                        missing = true;
                        break;
                    }
                }
            }
            if missing || lists.is_empty() {
                Vec::new()
            } else {
                lists.sort_by_key(|l| l.len());
                let mut cand = lists[0].to_vec();
                for l in &lists[1..] {
                    cand = intersect_sorted(&cand, l);
                    if cand.is_empty() {
                        break;
                    }
                }
                cand.into_iter().filter(|&idx| blocks[idx].contains(q)).collect()
            }
        };
        let json_hits = hits.into_iter().map(|i| Json::Int(i as i64)).collect();
        match_entries.push((q.to_string(), Json::Arr(json_hits)));
    }

    Ok(Json::Obj(vec![
        ("block_count".to_string(), Json::Int(blocks.len() as i64)),
        ("matches".to_string(), Json::Obj(match_entries)),
    ]))
}

fn dispatch_op(op: &str, input: &Json, allow_batch: bool) -> Result<Json, String> {
    match op {
        "ping" => op_ping(input),
        "fnv1a64" => op_fnv1a64(input),
        "reversible_pack" => op_reversible_pack(input),
        "reversible_unpack" => op_reversible_unpack(input),
        "jsonl_scan" => op_jsonl_scan(input),
        "ngram_search" => op_ngram_search(input),
        "batch" => {
            if !allow_batch {
                return Err("nested batch is not allowed".to_string());
            }
            let items = input.as_arr().ok_or_else(|| "batch input must be array".to_string())?;
            let mut results = Vec::with_capacity(items.len());
            for item in items {
                let sub_op = item
                    .get("op")
                    .and_then(Json::as_str)
                    .ok_or_else(|| "batch item missing op".to_string())?;
                let sub_input = item.get("input").unwrap_or(&Json::Null);
                results.push(dispatch_op(sub_op, sub_input, false)?);
            }
            Ok(Json::Arr(results))
        }
        _ => Err(format!("unsupported op: {}", op)),
    }
}

fn handle(line: &str, with_id: bool) -> String {
    let doc = match JsonParser::new(line).parse_doc() {
        Ok(v) => v,
        Err(msg) => {
            let mut out = String::new();
            Json::Obj(vec![("error".to_string(), Json::Str(msg))]).encode(&mut out);
            return out;
        }
    };
    let req_id = if with_id {
        match doc.get("id").and_then(Json::as_u64) {
            Some(id) => Some(id),
            None => {
                let mut out = String::new();
                Json::Obj(vec![("error".to_string(), Json::Str("missing id".to_string()))]).encode(&mut out);
                return out;
            }
        }
    } else {
        None
    };

    let res = match doc.get("op").and_then(Json::as_str) {
        Some(op) => dispatch_op(op, doc.get("input").unwrap_or(&Json::Null), true),
        None => Err("missing op".to_string()),
    };

    let mut entries = Vec::new();
    if let Some(id) = req_id {
        entries.push(("id".to_string(), Json::Int(id as i64)));
    }
    match res {
        Ok(val) => entries.push(("result".to_string(), val)),
        Err(msg) => entries.push(("error".to_string(), Json::Str(msg))),
    }
    let mut out = String::new();
    Json::Obj(entries).encode(&mut out);
    out
}

fn main() {
    let daemon = env::args().any(|a| a == "--daemon");
    let stdin = io::stdin();
    let stdout = io::stdout();
    let mut out = io::BufWriter::new(stdout.lock());
    if daemon {
        for line in stdin.lock().lines() {
            match line {
                Ok(text) if !text.trim().is_empty() => {
                    let resp = handle(&text, true);
                    if writeln!(out, "{}", resp).is_err() || out.flush().is_err() {
                        break;
                    }
                }
                Ok(_) => {}
                Err(_) => break,
            }
        }
    } else {
        let mut buf = String::new();
        if stdin.lock().read_to_string(&mut buf).is_ok() {
            let _ = writeln!(out, "{}", handle(&buf, false));
            let _ = out.flush();
        }
    }
}
"""

_RUST_CDYLIB_SOURCE = r"""
#[no_mangle]
pub unsafe extern "C" fn makimono_fnv1a64(
    ptr: *const u8,
    len: usize,
    rounds: u32,
    out: *mut u64,
) -> i32 {
    if out.is_null() || (ptr.is_null() && len > 0) || rounds == 0 {
        return -1;
    }
    let slice = if len == 0 {
        &[][..]
    } else {
        core::slice::from_raw_parts(ptr, len)
    };
    let mut h: u64 = 0xcbf29ce484222325;
    for _ in 0..rounds {
        for &b in slice {
            h ^= b as u64;
            h = h.wrapping_mul(0x100000001b3);
        }
    }
    *out = h;
    0
}
"""

ADAPTER_GUIDE: list[dict[str, str]] = [
    {
        "pattern": "1_cli",
        "tier": "primary",
        "name": "RustCliAdapter (subprocess + JSON + batch)",
        "maintenance_cost": "lowest",
        "when_sufficient": "Recommended default for batch jobs (>=5 ms/call or call_many), file/log passes, and stdlib-only tools; falls back cleanly to Python.",
        "tradeoff": "Process spawn costs ~2-4 ms per call, so group items with call_many or use pattern 4.",
    },
    {
        "pattern": "4_daemon",
        "tier": "primary",
        "name": "RustDaemonAdapter (persistent multiplexed NDJSON pipe)",
        "maintenance_cost": "low",
        "when_sufficient": "Sufficient for repeated calls and pipelined streams (call_many) without C ABI or wheel builds.",
        "tradeoff": "Long-lived subprocess lifecycle; payloads still serialize as JSON lines.",
    },
    {
        "pattern": "3_ctypes",
        "tier": "optional_gateway",
        "name": "RustCtypesAdapter (C ABI cdylib optional gateway)",
        "maintenance_cost": "high_unsafe_abi",
        "when_sufficient": "Optional gateway only for raw unbatchable <50us buffer loops when external wheels are disallowed.",
        "tradeoff": "Requires unsafe extern C pointers, explicit lengths, and manual memory lifetime control.",
    },
    {
        "pattern": "2_pyo3",
        "tier": "optional_gateway",
        "name": "RustPyO3Adapter (PyO3/maturin optional gateway)",
        "maintenance_cost": "medium_wheel_ci",
        "when_sufficient": "Optional gateway only when ergonomic Python object/NumPy/GIL-free ABI3 wheels are genuinely warranted.",
        "tradeoff": "Needs maturin/PyO3 toolchain and wheel CI; gateway falls back to Python when not installed.",
    },
]


def _bench_workload(fn, calls: int) -> tuple[float, Any, str]:
    t0 = time.perf_counter()
    last: Any = ""
    backend = "python"
    for _ in range(calls):
        res = fn()
        if isinstance(res, dict) and "backend" in res and "result" in res:
            last = res["result"]
            backend = str(res["backend"])
        else:
            last = res
    wall_ms = (time.perf_counter() - t0) * 1000.0
    return wall_ms, last, backend


def probe_adapters(
    *,
    rustc: str | None = "rustc",
    micro_calls: int = 30,
    micro_bytes: int = 128,
    batch_calls: int = 4,
    batch_bytes: int = 32768,
    batch_rounds: int = 8,
    scan_calls: int = 16,
    scan_lines: int = 128,
    include_gateways: bool = False,
    cache_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Benchmark Pattern 1/4 primary adapters against Python across workloads (skipping Pattern 2/3 unless requested)."""
    if type(micro_calls) is not int or micro_calls < 1:
        raise ValueError("micro_calls must be positive")
    if type(micro_bytes) is not int or micro_bytes < 0:
        raise ValueError("micro_bytes must be nonnegative")
    if type(batch_calls) is not int or batch_calls < 1:
        raise ValueError("batch_calls must be positive")
    if type(batch_bytes) is not int or batch_bytes < 0:
        raise ValueError("batch_bytes must be nonnegative")
    if type(batch_rounds) is not int or batch_rounds < 1:
        raise ValueError("batch_rounds must be positive")
    if type(scan_calls) is not int or scan_calls < 1:
        raise ValueError("scan_calls must be positive")
    if type(scan_lines) is not int or scan_lines < 1:
        raise ValueError("scan_lines must be positive")

    micro_data = (bytes(range(256)) * ((micro_bytes // 256) + 1))[:micro_bytes]
    batch_data = (bytes(range(256)) * ((batch_bytes // 256) + 1))[:batch_bytes]
    micro_payload = {"hex": micro_data.hex(), "rounds": 1}
    batch_payload = {"hex": batch_data.hex(), "rounds": batch_rounds}
    scan_lines_list = [
        f'{{"seq":{i},"status":"{"error" if i % 19 == 0 else "ok"}","msg":"worker-{i % 7} trace-token-{i % 23}"}}'
        for i in range(scan_lines)
    ]
    scan_needles = ["error", "worker-3", "trace-token-17"]
    scan_payload = {"lines": scan_lines_list, "needles": scan_needles}

    rustc_path = _resolve_executable(rustc)
    compile_ms: dict[str, float | None] = {"bin": None, "cdylib": None}
    worker_cache_hit: bool | None = None

    with tempfile.TemporaryDirectory(prefix="makimono-rust-probe-") as td:
        tmp = Path(td)
        bin_path: Path | None = None
        so_path: Path | None = None
        if rustc_path is not None:
            worker_info = ensure_rust_worker(cache_dir=cache_dir or (tmp / "cache"), rustc=rustc_path)
            bin_path = worker_info["path"]
            compile_ms["bin"] = worker_info["compile_ms"]
            worker_cache_hit = worker_info["cache_hit"]
            if include_gateways:
                t1 = time.perf_counter()
                so_path = compile_rust_cdylib(_RUST_CDYLIB_SOURCE, tmp / "libaccel.so", rustc=rustc_path)
                compile_ms["cdylib"] = round((time.perf_counter() - t1) * 1000.0, 2)

        cli_adapter = RustCliAdapter(bin_path, fallback=py_builtin_dispatch)
        daemon_ctx = RustDaemonAdapter(bin_path, fallback=py_builtin_dispatch)
        pyo3_adapter = RustPyO3Adapter("makimono_pyo3_accel", "fnv1a64_hex", fallback=py_fnv1a64_hex) if include_gateways else None
        ctypes_adapter = RustCtypesAdapter(so_path, "makimono_fnv1a64", fallback=py_fnv1a64_hex) if include_gateways else None

        def _measure_suite(runners: list[tuple[str, Any, int]], logical_calls: int) -> tuple[dict[str, dict[str, Any]], Any]:
            rows: dict[str, dict[str, Any]] = {}
            py_ms = 0.0
            expected: Any = None
            for r_name, fn, iterations in runners:
                wall_ms, val, backend = _bench_workload(fn, iterations)
                if r_name == "python":
                    py_ms = wall_ms
                    expected = val
                per_call_us = (wall_ms * 1000.0) / logical_calls
                rows[r_name] = {
                    "backend": backend,
                    "calls": logical_calls,
                    "wall_ms": round(wall_ms, 3),
                    "per_call_us": round(per_call_us, 2),
                    "speedup_vs_python": 1.0 if r_name == "python" else (round(py_ms / wall_ms, 2) if wall_ms > 0 else None),
                    "parity_ok": val == expected,
                }
            return rows, expected

        results: dict[str, dict[str, Any]] = {}
        with daemon_ctx as daemon_adapter:
            for w_name, n_calls, raw_bytes, json_payload, rounds in (
                ("micro", micro_calls, micro_data, micro_payload, 1),
                ("batch", batch_calls, batch_data, batch_payload, batch_rounds),
            ):
                batch_items = [("fnv1a64", json_payload)] * n_calls
                runners: list[tuple[str, Any, int]] = [
                    ("python", lambda rb=raw_bytes, r=rounds: py_fnv1a64_hex(rb, r), n_calls),
                    ("1_cli", lambda jp=json_payload: cli_adapter.call("fnv1a64", jp), n_calls),
                    (
                        "1_cli_batch",
                        lambda items=batch_items: {
                            **(r := cli_adapter.call_many(items)),
                            "result": r["result"][-1],
                        },
                        1,
                    ),
                    ("4_daemon", lambda jp=json_payload: daemon_adapter.call("fnv1a64", jp), n_calls),
                    (
                        "4_daemon_batch",
                        lambda items=batch_items: {
                            **(r := daemon_adapter.call_many(items)),
                            "result": r["result"][-1],
                        },
                        1,
                    ),
                ]
                if include_gateways and pyo3_adapter is not None and ctypes_adapter is not None:
                    runners.append(("2_pyo3", lambda rb=raw_bytes, r=rounds: pyo3_adapter.call(rb, r), n_calls))
                    runners.append(("3_ctypes", lambda rb=raw_bytes, r=rounds: ctypes_adapter.call(rb, r), n_calls))
                rows, expected_digest = _measure_suite(runners, n_calls)
                results[w_name] = {
                    "calls": n_calls,
                    "bytes": len(raw_bytes),
                    "rounds": rounds,
                    "expected_digest": expected_digest,
                    "adapters": rows,
                }

            scan_items = [("jsonl_scan", scan_payload)] * scan_calls
            scan_runners: list[tuple[str, Any, int]] = [
                ("python", lambda sl=scan_lines_list, sn=scan_needles: py_jsonl_scan(sl, sn), scan_calls),
                ("1_cli", lambda sp=scan_payload: cli_adapter.call("jsonl_scan", sp), scan_calls),
                (
                    "1_cli_batch",
                    lambda items=scan_items: {
                        **(r := cli_adapter.call_many(items)),
                        "result": r["result"][-1],
                    },
                    1,
                ),
                ("4_daemon", lambda sp=scan_payload: daemon_adapter.call("jsonl_scan", sp), scan_calls),
                (
                    "4_daemon_batch",
                    lambda items=scan_items: {
                        **(r := daemon_adapter.call_many(items)),
                        "result": r["result"][-1],
                    },
                    1,
                ),
            ]
            scan_rows, expected_scan = _measure_suite(scan_runners, scan_calls)
            results["jsonl_scan"] = {
                "calls": scan_calls,
                "lines": scan_lines,
                "needles": len(scan_needles),
                "expected_digest": expected_scan["digest"],
                "adapters": scan_rows,
            }

    return {
        "rustc": rustc_path,
        "compile_ms": compile_ms,
        "worker_cache_hit": worker_cache_hit,
        "skipped_gateways": [] if include_gateways else ["2_pyo3", "3_ctypes"],
        "workloads": results,
        "guide": ADAPTER_GUIDE,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="makimono-rust-adapter",
        description="Focus on Pattern 1 (CLI) and Pattern 4 (daemon) Rust adapters with verified binary cache and optional Pattern 2/3 gateways.",
    )
    sub = parser.add_subparsers(dest="sub")

    p_probe = sub.add_parser("probe", help="benchmark Pattern 1 & 4 adapters against Python (skipping 2/3 gateways unless --include-gateways)")
    p_probe.add_argument("--micro-calls", type=int, default=30)
    p_probe.add_argument("--micro-bytes", type=int, default=128)
    p_probe.add_argument("--batch-calls", type=int, default=4)
    p_probe.add_argument("--batch-bytes", type=int, default=32768)
    p_probe.add_argument("--batch-rounds", type=int, default=8)
    p_probe.add_argument("--scan-calls", type=int, default=16)
    p_probe.add_argument("--scan-lines", type=int, default=128)
    p_probe.add_argument("--include-gateways", action="store_true", help="also include Pattern 2 (PyO3) and Pattern 3 (ctypes) optional gateways")
    p_probe.add_argument("--cache-dir", type=Path, help="directory for CaChereCyCle-backed worker cache")
    p_probe.add_argument("--no-rustc", action="store_true", help="skip rustc compilation and run pure-Python fallbacks")
    p_probe.add_argument("--json", action="store_true")

    p_build = sub.add_parser("build", help="compile once and cache the verified dual-mode Rust worker binary")
    p_build.add_argument("--cache-dir", type=Path, help="directory for CaChereCyCle-backed worker cache")
    p_build.add_argument("--no-rustc", action="store_true")
    p_build.add_argument("--json", action="store_true")

    p_run = sub.add_parser("run", help="run an operation through Pattern 1 (cli) or Pattern 4 (daemon) with Python fallback")
    p_run.add_argument("--mode", choices=("cli", "daemon"), default="daemon")
    p_run.add_argument("--op", default="ping", help="built-in operation (e.g. ping, fnv1a64, reversible_pack, jsonl_scan, ngram_search, batch)")
    p_run.add_argument("--input", help="JSON input payload (reads stdin if omitted when stdin is piped)")
    p_run.add_argument("--bin", type=Path, dest="bin_path", help="explicit worker executable path")
    p_run.add_argument("--cache-dir", type=Path, help="directory for CaChereCyCle-backed worker cache")
    p_run.add_argument("--no-rustc", action="store_true")
    p_run.add_argument("--json", action="store_true")

    p_guide = sub.add_parser("guide", help="print maintenance and breakeven guidance for Pattern 1/4 vs 2/3 gateways")
    p_guide.add_argument("--json", action="store_true")

    p_scaf = sub.add_parser("scaffold-pyo3", help="emit minimal ABI3 PyO3/maturin gateway files")
    p_scaf.add_argument("--name", default="makimono_pyo3_accel", help="Cargo crate name")
    p_scaf.add_argument("--module", help="Python extension module name (defaults to --name)")
    p_scaf.add_argument("--symbol", default="fnv1a64_hex", help="Exported #[pyfunction] symbol")
    p_scaf.add_argument("--out", type=Path, help="optional directory to write scaffold files")
    p_scaf.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    cmd = args.sub or "probe"
    if cmd == "guide":
        if getattr(args, "json", False):
            print(json.dumps(ADAPTER_GUIDE, ensure_ascii=False, indent=2))
        else:
            for item in ADAPTER_GUIDE:
                print(f"[{item['tier']}] {item['pattern']} ({item['maintenance_cost']}): {item['when_sufficient']}")
        return 0
    if cmd == "build":
        try:
            info = ensure_rust_worker(
                cache_dir=args.cache_dir,
                rustc=None if args.no_rustc else "rustc",
            )
        except (OSError, subprocess.SubprocessError, IntegrityError, RustAdapterError, ValueError) as exc:
            sys.stderr.write(f"build: {exc}\n")
            return 2
        out = {**info, "path": str(info["path"]) if info["path"] is not None else None}
        if args.json:
            print(json.dumps(out, ensure_ascii=False, indent=2))
        else:
            print(
                f"path={out['path'] or 'none'} cache_hit={out['cache_hit']} "
                f"compile_ms={out['compile_ms']} bytes={out['binary_bytes']}"
            )
        return 0
    if cmd == "run":
        if args.input is not None:
            raw_in = args.input
        elif not sys.stdin.isatty():
            raw_in = sys.stdin.read()
        else:
            raw_in = ""
        try:
            payload = json.loads(raw_in) if raw_in.strip() else None
        except json.JSONDecodeError as exc:
            sys.stderr.write(f"run: invalid JSON input: {exc}\n")
            return 2
        try:
            worker = open_rust_worker(
                mode=args.mode,
                executable=args.bin_path,
                cache_dir=args.cache_dir,
                rustc=None if args.no_rustc else "rustc",
                fallback=py_builtin_dispatch,
            )
            with worker:
                res = worker.call(args.op, payload)
        except (ValueError, TypeError, IntegrityError, RustAdapterError, subprocess.SubprocessError) as exc:
            sys.stderr.write(f"run: {exc}\n")
            return 2
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(json.dumps(res["result"], ensure_ascii=False))
        return 0
    if cmd == "scaffold-pyo3":
        try:
            files = pyo3_gateway_scaffold(args.name, module_name=args.module, symbol=args.symbol)
        except ValueError as exc:
            sys.stderr.write(f"scaffold-pyo3: {exc}\n")
            return 2
        if args.out is not None:
            root = Path(args.out).resolve()
            for rel, content in files.items():
                dest = root / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(content, encoding="utf-8")
        if args.json:
            print(json.dumps(files, ensure_ascii=False, indent=2))
        else:
            for rel in files:
                print(f"=== {rel} ===")
                if args.out is None:
                    sys.stdout.write(files[rel])
        return 0

    try:
        report = probe_adapters(
            rustc=None if getattr(args, "no_rustc", False) else "rustc",
            micro_calls=getattr(args, "micro_calls", 30),
            micro_bytes=getattr(args, "micro_bytes", 128),
            batch_calls=getattr(args, "batch_calls", 4),
            batch_bytes=getattr(args, "batch_bytes", 32768),
            batch_rounds=getattr(args, "batch_rounds", 8),
            scan_calls=getattr(args, "scan_calls", 16),
            scan_lines=getattr(args, "scan_lines", 128),
            include_gateways=getattr(args, "include_gateways", False),
            cache_dir=getattr(args, "cache_dir", None),
        )
    except (ValueError, TypeError, IntegrityError, RustAdapterError) as exc:
        sys.stderr.write(f"probe: {exc}\n")
        return 2
    if getattr(args, "json", False):
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(
            f"rustc={report['rustc'] or 'none'} compile_ms={report['compile_ms']} "
            f"cache_hit={report['worker_cache_hit']} skipped_gateways={report['skipped_gateways']}"
        )
        for w_name, w in report["workloads"].items():
            desc = (
                f"lines={w['lines']} needles={w['needles']}"
                if "lines" in w
                else f"bytes={w['bytes']} rounds={w['rounds']}"
            )
            print(f"[{w_name}: calls={w['calls']} {desc}]")
            for a_name, row in w["adapters"].items():
                print(
                    f"  {a_name:<14} backend={row['backend']:<15} "
                    f"wall={row['wall_ms']}ms ({row['per_call_us']}us/call) "
                    f"speedup={row['speedup_vs_python']}x parity={row['parity_ok']}"
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
