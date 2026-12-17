"""Offline model preparation regressions against the locked CCCC verifier."""
import hashlib
import io
import os

import pytest

from makimonolib import _cacherecycle, model_prepare as models

RAW = b"small model fixture"
SHA = hashlib.sha256(RAW).hexdigest()
URL = "https://example.invalid/model"


def test_verified_download_and_cache_hit(tmp_path, monkeypatch):
    target = tmp_path / "model.onnx"
    calls = []
    class Response(io.BytesIO):
        def read(self, n=-1):
            assert n > 0
            assert not target.exists()
            return super().read(n)
    def fetch(*args, **kwargs):
        calls.append(1)
        return Response(RAW)
    monkeypatch.setattr(models.urllib.request, "urlopen", fetch)
    result = models.prepare_model_file(URL, target, sha256=SHA, size=len(RAW))
    assert result == {"bytes": len(RAW), "sha256": SHA, "cache_hit": False,
                      "sha256_verified_against_pin": True}
    assert target.read_bytes() == RAW
    assert models.prepare_model_file(URL, target, sha256=SHA, size=len(RAW))["cache_hit"]
    assert calls == [1]
    assert list(tmp_path.iterdir()) == [target]
    assert models.verify_stream is _cacherecycle.verify_stream
    assert models.verify_model_file(target, sha256=SHA, max_bytes=len(RAW)) == {
        "bytes": len(RAW), "sha256": SHA,
    }
    with pytest.raises(models.IntegrityError):
        models.verify_model_file(target, sha256=SHA, max_bytes=len(RAW) - 1)


@pytest.mark.parametrize("raw", [RAW[:-1], RAW + b"!", b"x" * len(RAW)])
def test_invalid_download_never_publishes(tmp_path, monkeypatch, raw):
    target = tmp_path / "model.gguf"
    monkeypatch.setattr(models.urllib.request, "urlopen", lambda *a, **kw: io.BytesIO(raw))
    with pytest.raises(_cacherecycle.IntegrityError):
        models.prepare_model_file(URL, target, sha256=SHA, size=len(RAW))
    assert list(tmp_path.iterdir()) == []


def test_corrupt_cache_rejected_without_network(tmp_path, monkeypatch):
    target = tmp_path / "model.gguf"
    target.write_bytes(b"x" * len(RAW))
    def no_network(*a, **kw):
        pytest.fail("corrupt cache must not trigger a download")
    monkeypatch.setattr(models.urllib.request, "urlopen", no_network)
    with pytest.raises(_cacherecycle.IntegrityError):
        models.prepare_model_file(URL, target, sha256=SHA, size=len(RAW))


def test_interruption_cleans_staging(tmp_path, monkeypatch):
    class Interrupted(io.BytesIO):
        def read(self, n=-1):
            raise OSError("interrupted")
    monkeypatch.setattr(models.urllib.request, "urlopen", lambda *a, **kw: Interrupted(RAW))
    with pytest.raises(RuntimeError, match="failed after 1 attempts"):
        models.prepare_model_file(URL, tmp_path / "model.gguf", sha256=SHA,
                                  size=len(RAW), retries=1)
    assert list(tmp_path.iterdir()) == []


def test_unpinned_is_explicit_and_not_reported_as_verified(tmp_path, monkeypatch):
    target = tmp_path / "model.onnx"
    monkeypatch.setattr(models.urllib.request, "urlopen", lambda *a, **kw: io.BytesIO(RAW))
    with pytest.raises(ValueError, match="pinned"):
        models.prepare_model_file(URL, target, sha256=None)
    result = models.prepare_model_file(URL, target, sha256=None, allow_unverified=True)
    assert result["sha256"] == SHA and not result["sha256_verified_against_pin"]


def test_max_bytes_is_enforced(tmp_path, monkeypatch):
    monkeypatch.setattr(models.urllib.request, "urlopen", lambda *a, **kw: io.BytesIO(RAW))
    with pytest.raises(_cacherecycle.IntegrityError):
        models.prepare_model_file(URL, tmp_path / "model.gguf", sha256=SHA,
                                  max_bytes=len(RAW) - 1)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("raw, length", [(b"", None), (RAW[:-1], len(RAW))])
def test_incomplete_exploration_preserves_previous_model(tmp_path, monkeypatch, raw, length):
    target = tmp_path / "model.gguf"
    target.write_bytes(RAW)
    response = io.BytesIO(raw)
    response.length = length
    monkeypatch.setattr(models.urllib.request, "urlopen", lambda *a, **kw: response)
    with pytest.raises(models.IntegrityError):
        models.prepare_model_file(URL, target, sha256=None, allow_unverified=True)
    assert target.read_bytes() == RAW
    assert not list(tmp_path.glob("*.part"))


def test_empty_cache_is_not_a_model(tmp_path, monkeypatch):
    from makimonolib import model_runtime

    target = tmp_path / "model.onnx"
    target.touch()
    empty_sha = hashlib.sha256(b"").hexdigest()
    with pytest.raises(models.IntegrityError, match="empty model size"):
        models.prepare_model_file(URL, target, sha256=empty_sha)
    with pytest.raises(models.IntegrityError, match="empty model size"):
        models.verify_model_file(target, sha256=empty_sha, size=0)

    def no_launch(*args, **kwargs):
        pytest.fail("empty model must be rejected before inspecting or launching a runtime")

    monkeypatch.setattr(model_runtime, "verify_model_runtime", no_launch)
    monkeypatch.setattr(model_runtime.subprocess, "Popen", no_launch)
    with pytest.raises(model_runtime.ModelRuntimeError, match="Model size"):
        with model_runtime.owned_model_server(
            tmp_path / "runtime", target, model_sha256=empty_sha, model_size=0,
            runtime={}, alias="fixture", server={},
        ):
            pytest.fail("empty model reached the server context")


@pytest.mark.parametrize("timeout", [float("nan"), float("inf"), True, 0, -1])
def test_invalid_timeout_before_cache_lookup(tmp_path, timeout):
    target = tmp_path / "model.gguf"
    target.write_bytes(RAW)
    with pytest.raises(ValueError):
        models.prepare_model_file(URL, target, sha256=SHA, timeout=timeout)


def test_local_readiness_budget_and_ownership(monkeypatch):
    from importlib.util import module_from_spec, spec_from_file_location
    from pathlib import Path
    from types import SimpleNamespace

    # Exercise the client as a standalone vendor file without package siblings.
    spec = spec_from_file_location("model_runtime", Path(models.__file__).with_name("model_runtime.py"))
    assert spec and spec.loader
    runtime = module_from_spec(spec)
    spec.loader.exec_module(runtime)

    client = runtime.LocalModelClient("http://127.0.0.1:8080")
    clock = [0.0]
    probes = []
    def sleep(seconds):
        clock[0] += seconds
    def request(path, *, timeout):
        assert path == "/health"
        probes.append(timeout)
        if len(probes) == 1:
            raise runtime.ModelRuntimeError("starting")
        return {"status": "ok"}

    monkeypatch.setattr(runtime, "time", SimpleNamespace(monotonic=lambda: clock[0], sleep=sleep))
    monkeypatch.setattr(client, "request", request)
    client.wait_ready(timeout=0.5)
    assert probes == [0.5, 0.25]
    with pytest.raises(runtime.ModelRuntimeError, match="exited"):
        client.wait_ready(timeout=1, process=SimpleNamespace(poll=lambda: 1))
    assert len(probes) == 2
    for timeout in (0, -1, True, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            client.wait_ready(timeout=timeout)
    probes.clear()
    with pytest.raises(runtime.ModelRuntimeError, match="deadline"):
        client.wait_ready(timeout=0.125)
    assert probes == [0.125]
    assert clock[0] == 0.375

    # A healthy reply may be returned just as the owned child exits.
    # An already-running, unowned endpoint must retain its existing contract.
    monkeypatch.setattr(client, "request", lambda *a, **kw: {"status": "ok"})
    with pytest.raises(runtime.ModelRuntimeError, match="exited"):
        client.wait_ready(timeout=1, process=SimpleNamespace(poll=iter((None, 1)).__next__))
    client.wait_ready(timeout=1, process=SimpleNamespace(poll=iter((None, None)).__next__))
    client.wait_ready(timeout=1)


@pytest.mark.skipif(not hasattr(os, "pidfd_open"), reason="Linux pidfd")
def test_detached_process_rejects_reused_pid_and_reaps_owned_worker(tmp_path):
    import sys
    from makimonolib import model_runtime as runtime

    log = tmp_path / "model.log"
    receipt = log.with_name(".model.log.owner")
    proc = runtime.start_detached_model([sys.executable, "-c", "import time; time.sleep(60)"], log)
    try:
        original = receipt.read_text()
        with pytest.raises(FileExistsError):
            runtime.start_detached_model(["unused"], log)
        receipt.write_text("0" * 64 + f" {proc.pid}")
        with pytest.raises(runtime.ModelRuntimeError, match="ownership mismatch"):
            runtime.stop_detached_model(log)
        assert proc.poll() is None
        receipt.write_text(original)
        assert runtime.stop_detached_model(log) == "process"
        assert proc.wait(timeout=2) != 0
        assert runtime.stop_detached_model(log) == "absent"
    finally:
        proc.kill()
        proc.wait()


def test_detached_container_uses_immutable_id_and_owner_label(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from makimonolib import model_runtime as runtime

    log = tmp_path / "model.log"
    calls = []
    cid = "a" * 64
    def run(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(stdout=cid if command[1] == "run" else owner)
    monkeypatch.setattr(runtime.subprocess, "run", run)
    runtime.start_detached_model(["docker", "run", "--detach", "--name", "example", "image"],
                                 log, container=True)
    owner = "foreign"
    with pytest.raises(runtime.ModelRuntimeError, match="ownership mismatch"):
        runtime.stop_detached_model(log)
    assert [cmd[1] for cmd in calls] == ["run", "inspect"]
    owner = calls[0][4].split("=")[1]
    assert runtime.stop_detached_model(log, inspection=tmp_path / "container.json") == "container"
    assert calls[-3:] == [["docker", "inspect", cid], ["docker", "logs", cid], ["docker", "rm", "-f", cid]]
