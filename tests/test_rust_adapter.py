"""Tests for Pattern 1 (CLI) & Pattern 4 (daemon) Rust adapters, verified worker cache, and Pattern 2/3 gateways."""
from __future__ import annotations

import ctypes
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import types

import pytest

from makimonolib import _cacherecycle
from makimonolib import rust_adapter as ra


def test_python_fallback_parity_across_all_four_adapters(tmp_path: Path) -> None:
    sample = b"hello\x00world"
    expected = ra.py_fnv1a64_hex(sample, rounds=3)
    payload = {"hex": sample.hex(), "rounds": 3}

    cli = ra.RustCliAdapter(tmp_path / "missing_bin", fallback=ra.py_fnv1a64_hex)
    assert cli.available is False
    assert cli.call("fnv1a64", payload) == {
        "backend": "python_fallback",
        "fallback_reason": "binary_unavailable",
        "result": expected,
    }
    assert cli.call_many([])["result"] == []
    assert cli.call_many([("fnv1a64", payload), ("fnv1a64", payload)])["result"] == [expected, expected]

    pyo3 = ra.RustPyO3Adapter("makimono_missing_pyo3_mod", "fnv1a64_hex", fallback=ra.py_fnv1a64_hex)
    assert pyo3.available is False
    res_pyo3 = pyo3.call(sample, 3)
    assert res_pyo3["backend"] == "python_fallback" and res_pyo3["result"] == expected

    ct = ra.RustCtypesAdapter(tmp_path / "missing.so", fallback=ra.py_fnv1a64_hex)
    assert ct.available is False
    assert ct.call(sample, 3) == {
        "backend": "python_fallback",
        "fallback_reason": "library_unavailable",
        "result": expected,
    }

    with ra.RustDaemonAdapter(tmp_path / "missing_daemon", fallback=ra.py_fnv1a64_hex) as daemon:
        assert daemon.available is False
        assert daemon.call("fnv1a64", payload) == {
            "backend": "python_fallback",
            "fallback_reason": "binary_unavailable",
            "result": expected,
        }
        assert daemon.call_many([("fnv1a64", payload)])["result"] == [expected]


def test_builtin_ops_reference_and_reversible_codec(tmp_path: Path) -> None:
    worker = ra.open_rust_worker(
        mode="daemon",
        executable=tmp_path / "missing",
        rustc=None,
        fallback=ra.py_builtin_dispatch,
    )
    with worker:
        ping = worker.ping("hello-🦀")["result"]
        assert ping == {"ok": True, "ops": list(ra.BUILTIN_OPS), "echo": "hello-🦀"}

        # Exercise empty, run >= 3, run > 130, and non-run literal segments.
        raw_samples = [
            b"",
            b"abc",
            b"Z" * 3,
            b"X" * 300 + b"\x00\x01\x02" + b"Y" * 131 + bytes(range(32)),
        ]
        for raw in raw_samples:
            packed = worker.call("reversible_pack", {"hex": raw.hex()})["result"]
            assert packed["raw_bytes"] == len(raw)
            unpacked = worker.call("reversible_unpack", {"frame_hex": packed["frame_hex"]})["result"]
            assert unpacked["hex"] == raw.hex()
            assert unpacked["fnv1a64"] == packed["fnv1a64"]

        packed_utf8 = worker.call("reversible_pack", {"utf8": "日本語テスト🦀AAAA"})["result"]
        unpacked_utf8 = worker.call(
            "reversible_unpack", {"frame_hex": packed_utf8["frame_hex"], "as": "utf8"}
        )["result"]
        assert unpacked_utf8["utf8"] == "日本語テスト🦀AAAA"

        # Tampered checksum / truncated frame must fail loudly.
        frame = bytearray(ra.py_reversible_pack_bytes(b"secret-cache-payload"))
        frame[-1] ^= 0xFF
        with pytest.raises(ValueError, match="checksum mismatch"):
            ra.py_reversible_unpack_bytes(bytes(frame))
        with pytest.raises(ValueError, match="truncated"):
            ra.py_reversible_unpack_bytes(b"MKRC1")

        scan = worker.call(
            "jsonl_scan",
            {"lines": ['{"a":1}', "   \t ", "error: 日本語", "error: ok"], "needles": ["error", "missing", "error"]},
        )["result"]
        assert scan["line_count"] == 4
        assert scan["nonempty_count"] == 3
        assert scan["matches"] == {"error": [2, 3], "missing": []}

        ng = worker.call(
            "ngram_search",
            {
                "blocks": ["東京特許許可局🦀", "rust daemon pipe", "特許庁テスト", "only z"],
                "queries": ["", "🦀", "特許", "東京特許許可局", "pipe", "absent"],
            },
        )["result"]
        assert ng["matches"] == {
            "": [0, 1, 2, 3],
            "🦀": [0],
            "特許": [0, 2],
            "東京特許許可局": [0],
            "pipe": [1],
            "absent": [],
        }

        with pytest.raises(ValueError, match="nested batch"):
            worker.call("batch", [{"op": "batch", "input": []}])


def test_probe_adapters_no_rustc_mode_skips_gateways_by_default(capsys: pytest.CaptureFixture[str]) -> None:
    assert (
        ra.main(
            [
                "probe",
                "--no-rustc",
                "--micro-calls",
                "2",
                "--batch-calls",
                "1",
                "--batch-bytes",
                "64",
                "--scan-calls",
                "2",
                "--scan-lines",
                "16",
                "--json",
            ]
        )
        == 0
    )
    report = json.loads(capsys.readouterr().out)
    assert report["rustc"] is None
    assert report["compile_ms"] == {"bin": None, "cdylib": None}
    assert report["skipped_gateways"] == ["2_pyo3", "3_ctypes"]
    assert set(report["workloads"]) == {"micro", "batch", "jsonl_scan"}
    for w_name, workload in report["workloads"].items():
        assert "2_pyo3" not in workload["adapters"]
        assert "3_ctypes" not in workload["adapters"]
        for a_name, row in workload["adapters"].items():
            assert row["parity_ok"] is True, (w_name, a_name)
            if a_name != "python":
                assert row["backend"] == "python_fallback"


def test_pyo3_adapter_gateway_and_scaffold(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_mod = types.ModuleType("fake_pyo3_ext")
    fake_mod.fnv1a64_hex = lambda data, rounds=1: ra.py_fnv1a64_hex(data, rounds)
    monkeypatch.setitem(sys.modules, "fake_pyo3_ext", fake_mod)

    adapter = ra.RustPyO3Adapter("fake_pyo3_ext", "fnv1a64_hex")
    assert adapter.available is True
    assert adapter.call(b"abc", 2) == {
        "backend": "rust_pyo3",
        "fallback_reason": None,
        "result": ra.py_fnv1a64_hex(b"abc", 2),
    }

    with pytest.raises(ra.RustAdapterError, match="no callable 'missing_sym'"):
        ra.RustPyO3Adapter("fake_pyo3_ext", "missing_sym")

    with pytest.raises(ValueError, match="crate_name"):
        ra.pyo3_gateway_scaffold("bad-crate")

    out_dir = tmp_path / "crate"
    assert ra.main(["scaffold-pyo3", "--name", "fast_hash", "--out", str(out_dir), "--json"]) == 0
    files = json.loads(capsys.readouterr().out)
    assert "abi3-py312" in files["Cargo.toml"]
    assert "py.allow_threads" in files["src/lib.rs"]
    assert (out_dir / "Cargo.toml").is_file() and (out_dir / "src" / "lib.rs").is_file()


def test_present_failures_timeout_and_bounds_never_masked(tmp_path: Path) -> None:
    err_cli = tmp_path / "err_cli"
    err_cli.write_text('#!/bin/sh\necho \'{"error":"boom"}\'\n', encoding="utf-8")
    err_cli.chmod(0o755)
    with pytest.raises(ra.RustAdapterError, match="boom"):
        ra.RustCliAdapter(err_cli, fallback=ra.py_builtin_dispatch).call("fnv1a64", {"hex": "00", "rounds": 1})

    fail_cli = tmp_path / "fail_cli"
    fail_cli.write_text("#!/bin/sh\nexit 3\n", encoding="utf-8")
    fail_cli.chmod(0o755)
    with pytest.raises(subprocess.CalledProcessError):
        ra.RustCliAdapter(fail_cli, fallback=ra.py_builtin_dispatch).call("fnv1a64", {"hex": "00", "rounds": 1})

    with pytest.raises(ValueError, match="exceeds byte limit"):
        ra.RustCliAdapter(tmp_path / "missing", fallback=ra.py_builtin_dispatch, max_input_bytes=4).call(
            "fnv1a64", {"hex": "00"}
        )

    with pytest.raises(ValueError, match="nested batch"):
        ra.RustCliAdapter(tmp_path / "missing", fallback=ra.py_builtin_dispatch).call_many([("batch", [])])

    with pytest.raises(ra.RustAdapterError, match="unavailable"):
        ra.call_rust_cli(None, "fnv1a64", {"hex": "00"})

    # Daemon errors: unexpected exit, id mismatch, output byte overflow, timeout
    exit_daemon = tmp_path / "exit_daemon"
    exit_daemon.write_text("#!/bin/sh\nread line\nexit 0\n", encoding="utf-8")
    exit_daemon.chmod(0o755)
    d1 = ra.RustDaemonAdapter(exit_daemon, fallback=ra.py_builtin_dispatch)
    with pytest.raises(ra.RustAdapterError, match="exited unexpectedly"):
        d1.call("fnv1a64", {"hex": "00"})
    assert d1._proc is None

    mismatch_daemon = tmp_path / "mismatch_daemon"
    mismatch_daemon.write_text('#!/bin/sh\nread line\necho \'{"id":999,"result":"ok"}\'\n', encoding="utf-8")
    mismatch_daemon.chmod(0o755)
    d2 = ra.RustDaemonAdapter(mismatch_daemon, fallback=ra.py_builtin_dispatch)
    with pytest.raises(ra.RustAdapterError, match="id mismatch"):
        d2.call("fnv1a64", {"hex": "00"})
    assert d2._proc is None

    loud_daemon = tmp_path / "loud_daemon"
    loud_daemon.write_text('#!/bin/sh\nread line\necho \'{"id":1,"result":"0123456789abcdef"}\'\n', encoding="utf-8")
    loud_daemon.chmod(0o755)
    d3 = ra.RustDaemonAdapter(loud_daemon, max_output_bytes=8)
    with pytest.raises(ra.RustAdapterError, match="output exceeds byte limit"):
        d3.call("fnv1a64", {"hex": "00"})
    assert d3._proc is None

    slow_daemon = tmp_path / "slow_daemon"
    slow_daemon.write_text("#!/bin/sh\nexec sleep 5\n", encoding="utf-8")
    slow_daemon.chmod(0o755)
    with ra.RustDaemonAdapter(slow_daemon, timeout=0.15, fallback=ra.py_builtin_dispatch) as d4:
        with pytest.raises(ra.RustAdapterError, match="timed out"):
            d4.ping("slow")
        assert d4._proc is None


def test_public_makimono_exports_guide_and_recommend(capsys: pytest.CaptureFixture[str]) -> None:
    import makimono

    for sym in (
        "RustAdapterError",
        "RustCliAdapter",
        "RustPyO3Adapter",
        "RustCtypesAdapter",
        "RustDaemonAdapter",
        "call_rust_cli",
        "ensure_rust_worker",
        "open_rust_worker",
        "py_builtin_dispatch",
        "recommend_adapter",
        "pyo3_gateway_scaffold",
        "probe_adapters",
    ):
        assert hasattr(makimono, sym)
    assert makimono.RustCliAdapter is ra.RustCliAdapter
    assert makimono.RustDaemonAdapter is ra.RustDaemonAdapter
    assert makimono.ensure_rust_worker is ra.ensure_rust_worker
    assert makimono.open_rust_worker is ra.open_rust_worker

    assert ra.main(["guide", "--json"]) == 0
    guide = json.loads(capsys.readouterr().out)
    assert [row["pattern"] for row in guide] == ["1_cli", "4_daemon", "3_ctypes", "2_pyo3"]
    assert [row["tier"] for row in guide] == ["primary", "primary", "optional_gateway", "optional_gateway"]

    assert ra.recommend_adapter(calls=1, work_us_per_call=100)["recommended"] == "python"
    assert ra.recommend_adapter(calls=1, work_us_per_call=10000)["recommended"] == "1_cli"
    assert ra.recommend_adapter(calls=100, work_us_per_call=200)["recommended"] == "4_daemon"


@pytest.mark.skipif(shutil.which("rustc") is None, reason="rustc unavailable")
def test_real_rustc_cache_and_cli_daemon_parity(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cache_dir = tmp_path / "rust-cache"

    # Cold compile stores in CaChereCyCle BinaryCache; second call is an instant warm hit.
    cold = ra.ensure_rust_worker(cache_dir=cache_dir)
    assert cold["cache_hit"] is False
    assert cold["path"] is not None and Path(cold["path"]).is_file()
    assert isinstance(cold["compile_ms"], float) and cold["compile_ms"] > 0

    warm = ra.ensure_rust_worker(cache_dir=cache_dir)
    assert warm["cache_hit"] is True
    assert warm["compile_ms"] == 0.0
    assert warm["path"] == cold["path"]
    assert warm["key"] == cold["key"]

    # Tampering materialized binary auto-repairs cleanly from verified BinaryCache.
    Path(warm["path"]).write_bytes(b"tampered")
    repaired = ra.ensure_rust_worker(cache_dir=cache_dir)
    assert repaired["cache_hit"] is True
    assert repaired["compile_ms"] == 0.0
    assert Path(repaired["path"]).stat().st_size == cold["binary_bytes"]

    bin_path = Path(repaired["path"])
    cli = ra.open_rust_worker(mode="cli", executable=bin_path, fallback=ra.py_builtin_dispatch)
    daemon = ra.open_rust_worker(mode="daemon", executable=bin_path, fallback=ra.py_builtin_dispatch)

    with cli, daemon:
        assert cli.ping("pong-1")["result"] == daemon.ping("pong-1")["result"] == ra.py_builtin_dispatch("ping", {"echo": "pong-1"})

        # Exact binary parity for fnv1a64 and reversible_pack / reversible_unpack (MKRC1).
        test_blobs = [
            b"",
            b"\x00\x01\x00hello\x00world",
            b"Q" * 135 + bytes(range(64)) + b"W" * 3,
            "日本語キャッシュ・Unicode\n\t\"quote\"🦀".encode("utf-8"),
        ]
        for raw in test_blobs:
            expected_hash = ra.py_fnv1a64_hex(raw, 4)
            c_h = cli.call("fnv1a64", {"hex": raw.hex(), "rounds": 4})
            d_h = daemon.call("fnv1a64", {"hex": raw.hex(), "rounds": 4})
            assert c_h["backend"] == "rust_cli" and c_h["result"] == expected_hash
            assert d_h["backend"] == "rust_daemon" and d_h["result"] == expected_hash

            py_pack = ra.py_builtin_dispatch("reversible_pack", {"hex": raw.hex()})
            c_pack = cli.call("reversible_pack", {"hex": raw.hex()})
            d_pack = daemon.call("reversible_pack", {"hex": raw.hex()})
            assert c_pack["result"] == py_pack
            assert d_pack["result"] == py_pack

            py_un = ra.py_builtin_dispatch("reversible_unpack", {"frame_hex": py_pack["frame_hex"]})
            assert cli.call("reversible_unpack", {"frame_hex": py_pack["frame_hex"]})["result"] == py_un
            assert daemon.call("reversible_unpack", {"frame_hex": py_pack["frame_hex"]})["result"] == py_un

        # JSONL scan and Unicode 2/3-gram block search parity (including escaped JSON control chars & emoji).
        scan_payload = {
            "lines": [
                '{"msg":"line1 \\"quoted\\"\\nnewline"}',
                "   \t\r  ",
                "日本語ログ trace-abc ✅",
                '{"level":"ERROR","msg":"trace-abc"}',
            ],
            "needles": ["trace-abc", "ERROR", "nonexistent"],
        }
        expected_scan = ra.py_builtin_dispatch("jsonl_scan", scan_payload)
        assert cli.call("jsonl_scan", scan_payload)["result"] == expected_scan
        assert daemon.call("jsonl_scan", scan_payload)["result"] == expected_scan

        ng_payload = {
            "blocks": ["東京特許許可局✅", "RustとPythonの境界", "特許ライセンス🦀", "plain ascii"],
            "queries": ["", "🦀", "特許", "東京特許許可局", "RustとPython", "missing"],
        }
        expected_ng = ra.py_builtin_dispatch("ngram_search", ng_payload)
        assert cli.call("ngram_search", ng_payload)["result"] == expected_ng
        assert daemon.call("ngram_search", ng_payload)["result"] == expected_ng

        # Corrupted MKRC1 frame fails explicitly in Rust too.
        bad_frame = bytearray(ra.py_reversible_pack_bytes(b"verify-error"))
        bad_frame[6] ^= 0x01
        with pytest.raises(ra.RustAdapterError, match="MKRC1"):
            daemon.call("reversible_unpack", {"frame_hex": bytes(bad_frame).hex()})

        # Multi-item pipelined call_many exceeding 16 KiB across >40 items in ONE persistent worker process.
        spawns_before = daemon.stats()["spawns"]
        bulk_items = [("fnv1a64", {"hex": (b"A" * 256 + bytes([i % 251])).hex(), "rounds": (i % 3) + 1}) for i in range(45)]
        expected_bulk = [ra.py_builtin_dispatch(op, pl) for op, pl in bulk_items]
        assert sum(len(json.dumps(pl)) for _, pl in bulk_items) > 16384

        cli_bulk = cli.call_many(bulk_items)
        daemon_bulk = daemon.call_many(bulk_items)
        assert cli_bulk["backend"] == "rust_cli" and cli_bulk["result"] == expected_bulk
        assert daemon_bulk["backend"] == "rust_daemon" and daemon_bulk["result"] == expected_bulk
        # Also test >256 KiB backpressure across the OS pipe buffer (exercising BlockingIOError resumption).
        big_raw = (bytes(range(256)) * 128)[:32768]
        big_items = [("fnv1a64", {"hex": big_raw.hex(), "rounds": 2})] * 4
        big_res = daemon.call_many(big_items)
        assert big_res["result"] == [ra.py_fnv1a64_hex(big_raw, 2)] * 4

        assert daemon.stats()["spawns"] == spawns_before
        proc = daemon._proc
    assert proc is not None and proc.poll() is not None

    # Corrupted BinaryCache .ccz must raise IntegrityError (never masked).
    ccz_path = cache_dir / "ccz" / f"{cold['key']}.ccz"
    ccz_bytes = bytearray(ccz_path.read_bytes())
    ccz_bytes[-1] ^= 0xFF
    ccz_path.write_bytes(bytes(ccz_bytes))
    with pytest.raises(_cacherecycle.IntegrityError):
        ra.ensure_rust_worker(cache_dir=cache_dir)


@pytest.mark.skipif(shutil.which("rustc") is None, reason="rustc unavailable")
def test_cli_build_run_and_probe_modes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cache_dir = tmp_path / "cli-cache"
    assert ra.main(["build", "--cache-dir", str(cache_dir), "--json"]) == 0
    built = json.loads(capsys.readouterr().out)
    assert built["cache_hit"] is False
    assert os.access(built["path"], os.X_OK)

    assert (
        ra.main(
            [
                "run",
                "--mode",
                "daemon",
                "--cache-dir",
                str(cache_dir),
                "--op",
                "reversible_pack",
                "--input",
                '{"utf8":"hi-rust"}',
                "--json",
            ]
        )
        == 0
    )
    run_res = json.loads(capsys.readouterr().out)
    assert run_res["backend"] == "rust_daemon"
    assert run_res["result"]["raw_bytes"] == 7

    assert (
        ra.main(
            [
                "run",
                "--mode",
                "cli",
                "--cache-dir",
                str(cache_dir),
                "--op",
                "jsonl_scan",
                "--input",
                '{"lines":["alpha","beta"],"needles":["beta"]}',
                "--json",
            ]
        )
        == 0
    )
    cli_run = json.loads(capsys.readouterr().out)
    assert cli_run["backend"] == "rust_cli"
    assert cli_run["result"]["matches"] == {"beta": [1]}

    # Standard input is read only for "--input -": an idle inherited pipe does not block an op without input.
    read_end, write_end = os.pipe()
    try:
        idle = subprocess.run(
            [sys.executable, "-m", "makimonolib.rust_adapter", "run", "--mode", "cli", "--cache-dir", str(cache_dir), "--op", "ping"],
            stdin=read_end, capture_output=True, text=True, timeout=60, cwd=Path(ra.__file__).resolve().parents[1],
        )
    finally:
        os.close(read_end)
        os.close(write_end)
    assert idle.returncode == 0, idle.stderr
    assert json.loads(idle.stdout)["echo"] is None
    piped = subprocess.run(
        [sys.executable, "-m", "makimonolib.rust_adapter", "run", "--mode", "cli", "--cache-dir", str(cache_dir),
         "--op", "ping", "--input", "-"],
        input='{"echo":"from-stdin"}', capture_output=True, text=True, timeout=60, cwd=Path(ra.__file__).resolve().parents[1],
    )
    assert piped.returncode == 0, piped.stderr
    assert json.loads(piped.stdout)["echo"] == "from-stdin"

    # Default probe focuses on 1 & 4 and skips 2 & 3 cdylib compilation.
    assert (
        ra.main(
            [
                "probe",
                "--cache-dir",
                str(cache_dir),
                "--micro-calls",
                "5",
                "--batch-calls",
                "2",
                "--batch-bytes",
                "4096",
                "--batch-rounds",
                "2",
                "--scan-calls",
                "4",
                "--scan-lines",
                "32",
                "--json",
            ]
        )
        == 0
    )
    default_probe = json.loads(capsys.readouterr().out)
    assert default_probe["worker_cache_hit"] is True
    assert default_probe["compile_ms"]["cdylib"] is None
    assert default_probe["skipped_gateways"] == ["2_pyo3", "3_ctypes"]
    for w_name in ("micro", "batch", "jsonl_scan"):
        adapters = default_probe["workloads"][w_name]["adapters"]
        assert set(adapters) == {"python", "1_cli", "1_cli_batch", "4_daemon", "4_daemon_batch"}
        assert all(row["parity_ok"] is True for row in adapters.values())

    # Optional --include-gateways exercises Pattern 2 & 3 gateways alongside Pattern 1 & 4.
    assert (
        ra.main(
            [
                "probe",
                "--cache-dir",
                str(cache_dir),
                "--micro-calls",
                "4",
                "--batch-calls",
                "2",
                "--batch-bytes",
                "2048",
                "--batch-rounds",
                "2",
                "--scan-calls",
                "2",
                "--scan-lines",
                "16",
                "--include-gateways",
                "--json",
            ]
        )
        == 0
    )
    gw_probe = json.loads(capsys.readouterr().out)
    assert gw_probe["skipped_gateways"] == []
    assert gw_probe["compile_ms"]["cdylib"] is not None
    assert gw_probe["workloads"]["batch"]["adapters"]["3_ctypes"]["backend"] == "rust_ctypes"
    assert gw_probe["workloads"]["batch"]["adapters"]["2_pyo3"]["parity_ok"] is True

    # Also verify direct ctypes negative C-ABI status returns -1 on rounds=0.
    so_path = ra.compile_rust_cdylib(ra._RUST_CDYLIB_SOURCE, tmp_path / "libaccel.so")
    lib = ctypes.CDLL(str(so_path))
    lib.makimono_fnv1a64.argtypes = (ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint64))
    lib.makimono_fnv1a64.restype = ctypes.c_int32
    out_val = ctypes.c_uint64(0)
    assert lib.makimono_fnv1a64(b"x", 1, 0, ctypes.byref(out_val)) == -1
