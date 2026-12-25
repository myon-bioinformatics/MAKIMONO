"""CI helper commands for makimono declarative workflows."""
from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from makimonolib.vendor_support import json_structure, load_cli_args

_cli_args = load_cli_args()


def _python_in_env() -> str:
    venv_py = ROOT / ".venv" / "bin" / "python"
    if venv_py.exists():
        return str(venv_py)
    return sys.executable


def cmd_public_resolver_smoke() -> int:
    path = ROOT / "makimonolib" / "github_public_resolver.py"
    _cli_args.run_command(_cli_args.Command([sys.executable, "-m", "py_compile", str(path)]), check=True, capture=False, cwd=ROOT)
    module = _cli_args.load_vendored("github_public_resolver_smoke", path)

    class Response(BytesIO):
        def __init__(self, url: str) -> None:
            super().__init__(b"")
            self.status = 200
            self._url = url
            self.headers: dict[str, str] = {}

        def getcode(self) -> int:
            return self.status

        def geturl(self) -> str:
            return self._url

    success = module.probe_url("https://example.test/x", opener=lambda req, timeout: Response(req.full_url))
    assert success["status"] == "reachable"
    assert success["checked_at"].endswith("+00:00")

    def error_opener(req, timeout):
        raise HTTPError(req.full_url, 404, "missing", {}, None)

    missing = module.probe_url("https://example.test/missing", opener=error_opener)
    assert missing["status"] == "not_found"
    assert missing["resolved_url"] == "https://example.test/missing"
    print(success["checked_at"], missing["status"])
    return 0


def cmd_check_runtime_requirements() -> int:
    with tempfile.NamedTemporaryFile(prefix="runtime-requirements-", suffix=".txt") as tmp:
        _cli_args.run_command(_cli_args.Command([
            "uv", "export", "--locked", "--no-dev", "--extra", "mcp", "--no-emit-project",
            "--no-header", "--no-annotate", "--format", "requirements-txt", "-o", tmp.name,
        ]), check=True, capture=False, cwd=ROOT)
        _cli_args.run_command(_cli_args.Command(["diff", "-u", "docker/runtime-requirements.txt", tmp.name]), check=True, capture=False, cwd=ROOT)
    return 0


def cmd_runtime_build(*, name: str, dockerfile: str, target: str, source_sha: str) -> int:
    image = f"mcp-lab-{name}"
    cmd = ["docker", "build", "--pull", "--no-cache", "--file", dockerfile]
    if target:
        cmd.extend(["--target", target])
    cmd.extend([
        "--build-arg", f"SOURCE_SHA={source_sha}",
        "--build-arg", f"BUILD_RUN={os.environ.get('GITHUB_RUN_ID', '')}",
        "--build-arg", f"BUILD_ATTEMPT={os.environ.get('GITHUB_RUN_ATTEMPT', '')}",
        "--tag", image, ".",
    ])
    _cli_args.run_command(_cli_args.Command(cmd), check=True, capture=False, cwd=ROOT)
    out_dir = ROOT / "test-results"
    out_dir.mkdir(parents=True, exist_ok=True)
    inspect_out = _cli_args.run_command(_cli_args.Command(["docker", "image", "inspect", image]), check=True, cwd=ROOT, capture=True).stdout
    (out_dir / "image-inspect.json").write_text(inspect_out, encoding="utf-8")
    return 0


def cmd_runtime_trust(*, name: str, trust_args: str) -> int:
    image = f"mcp-lab-{name}"
    extra = shlex.split(trust_args) if trust_args else []
    _cli_args.run_command(_cli_args.Command([
        "docker", "run", "--rm",
        "--mount", f"type=bind,source={ROOT / 'scripts' / 'check_runtime_trust.py'},target=/check_runtime_trust.py,readonly",
        "--mount", f"type=bind,source={ROOT / 'test-results'},target=/evidence",
        image, "python", "/check_runtime_trust.py", "--live", *extra, "--output", "/evidence/runtime-trust.json",
    ]), check=True, capture=False, cwd=ROOT)
    return 0


def cmd_check_galleria_imports() -> int:
    import fastmcp
    import gradio
    print(gradio.__version__, fastmcp.__version__)
    return 0


def cmd_check_python_exact(*, expected: str) -> int:
    actual = ".".join(map(str, sys.version_info[:3]))
    assert actual == expected, f"{actual} != {expected}: {sys.version}"
    print(sys.version)
    return 0


def cmd_docker_smoke_up(*, compose: str, overlay: str, build_mode: str) -> int:
    results_dir = ROOT / "test-results"
    results_dir.mkdir(parents=True, exist_ok=True)
    base = ["docker", "compose", "-f", compose]
    if overlay:
        base.extend(shlex.split(overlay))
    if build_mode == "parallel":
        pull_proc = subprocess.Popen([*base, "pull", "--quiet", "--ignore-buildable"], cwd=str(ROOT))
        _cli_args.run_command(_cli_args.Command([*base, "build", "--quiet"]), check=True, capture=False, cwd=ROOT)
        if pull_proc.wait() != 0:
            raise SystemExit(pull_proc.returncode)
        _cli_args.run_command(_cli_args.Command([*base, "up", "-d", "--no-build"]), check=True, capture=False, cwd=ROOT)
    else:
        _cli_args.run_command(_cli_args.Command([*base, "up", "--build", "-d"]), check=True, capture=False, cwd=ROOT)
    return 0


def cmd_wait_health(*, urls: list[str], attempts: int, sleep_seconds: float) -> int:
    for _ in range(attempts):
        all_ok = True
        for url in urls:
            try:
                with urllib.request.urlopen(url, timeout=5) as resp:
                    if resp.status >= 400:
                        all_ok = False
                        break
            except (urllib.error.URLError, OSError):
                all_ok = False
                break
        if all_ok:
            return 0
        time.sleep(sleep_seconds)
    for url in urls:
        _cli_args.run_command(_cli_args.Command(["curl", "-sf", url]), check=True, capture=False, cwd=ROOT)
    return 1


def cmd_docker_logs(*, compose: str, use_browser_extra: bool) -> int:
    prefix = ["uv", "run", "--locked", "--extra", "test", "--extra", "browser-test", "python"] if use_browser_extra else [_python_in_env()]
    env = {} if use_browser_extra else {"PYTHONPATH": str(ROOT)}
    _cli_args.run_command(_cli_args.Command([*prefix, "-m", "makimonolib.docker_logs", "capture", "--compose", compose, "--out", "test-results/docker-logs"]), check=True, capture=False, cwd=ROOT, env=_cli_args.build_env(env))
    _cli_args.run_command(_cli_args.Command([*prefix, "-m", "makimonolib.docker_logs", "timeline", "--dir", "test-results", "--out", "test-results/timeline.jsonl"]), check=True, capture=False, cwd=ROOT, env=_cli_args.build_env(env))
    return 0


def cmd_docker_dump_logs(*, compose_dir: str, services: list[str]) -> int:
    cwd = ROOT / compose_dir
    groups = [("compose ps", ["docker", "compose", "ps", "-a"])]
    groups.extend((svc, ["docker", "compose", "logs", "--no-color", svc]) for svc in services)
    for title, cmd in groups:
        print(f"::group::{title}", flush=True)
        _cli_args.run_command(_cli_args.Command(cmd), capture=False, cwd=cwd, check=False)
        print("::endgroup::", flush=True)
    return 0


def cmd_docker_smoke_down(*, compose: str, overlay: str) -> int:
    cmd = ["docker", "compose", "-f", compose]
    if overlay:
        cmd.extend(shlex.split(overlay))
    cmd.extend(["down", "-v"])
    _cli_args.run_command(_cli_args.Command(cmd), check=True, capture=False, cwd=ROOT)
    return 0


def cmd_verify_pages_outputs() -> int:
    required = [
        ROOT / "site" / "tools" / "index.html",
        ROOT / "site" / "tools" / "repository-diagnostics.json",
        ROOT / "site" / "lab" / "execution" / "index.html",
    ]
    missing = [str(p.relative_to(ROOT)) for p in required if not p.is_file() or p.stat().st_size == 0]
    if missing:
        raise SystemExit(f"missing or empty pages outputs: {missing}")
    return 0


def cmd_align_render_receipts(*, root: Path = ROOT) -> int:
    """Copy each locked provider's commit and blob into render_sources.toon (the lock follows main; the scroll repeats it)."""
    import json

    toon = json_structure()
    path = root / "makimonolib/render_sources.toon"
    manifest = toon.parse_toon(path.read_bytes())
    lock = json.loads((root / "vendor.lock.json").read_text(encoding="utf-8"))
    for name, provider in manifest["providers"].items():
        rows = [row for row in lock["files"] if row["repository"] == provider["repository"] and row["source"] == name + ".py"]
        if provider["placement"] != "source" or not rows:
            continue  # host-local, or pinned here and not vendored (DRAgoWing, toon)
        row, = rows
        provider["commit"] = row["commit"]
        provider["files"] = [{"path": row["source"], "blob_sha": row["blob_sha"]}]
        print(f"{name}: {row['commit']}")
    path.write_text(toon.dump_toon(manifest), encoding="utf-8")
    return 0


def cmd_follow_main_after() -> int:
    """Regenerate what depends on the followed sources: the terminal CSS, then the scroll's receipts."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("makimono_build_terminal_css", ROOT / "scripts/build_terminal_css.py")
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    return build.main([]) or cmd_align_render_receipts()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("public-resolver-smoke", help="Compile and exercise the standalone public resolver without dependencies.")
    sub.add_parser("check-runtime-requirements", help="Diff uv export output against docker/runtime-requirements.txt.")

    rb = sub.add_parser("runtime-build", help="Build pinned Docker runtime image and capture inspect output.")
    rb.add_argument("--name", required=True, help="Matrix image suffix.")
    rb.add_argument("--dockerfile", required=True, help="Dockerfile path.")
    rb.add_argument("--target", default="", help="Optional Dockerfile target.")
    rb.add_argument("--source-sha", required=True, help="Commit SHA build argument.")

    rt = sub.add_parser("runtime-trust", help="Verify container runtime trust inside built Docker image.")
    rt.add_argument("--name", required=True, help="Matrix image suffix.")
    rt.add_argument("--trust-args", default="", help="Extra arguments for check_runtime_trust.py.")

    sub.add_parser("check-galleria-imports", help="Import gradio and fastmcp and print versions.")

    cp = sub.add_parser("check-python-exact", help="Assert exact Python major.minor.patch.")
    cp.add_argument("--expected", required=True, help="Expected X.Y.Z version.")

    du = sub.add_parser("docker-smoke-up", help="Start Docker compose stack for smoke tests.")
    du.add_argument("--compose", required=True, help="Path to docker-compose.yml.")
    du.add_argument("--overlay", default="", help="Optional overlay flags.")
    du.add_argument("--build-mode", choices=("parallel", "up-build"), default="parallel", help="Build strategy.")

    wh = sub.add_parser("wait-health", help="Poll one or more health URLs until HTTP <400.")
    wh.add_argument("--url", action="append", required=True, dest="urls", help="Health URL to check.")
    wh.add_argument("--attempts", type=int, default=60, help="Maximum polling attempts.")
    wh.add_argument("--sleep", type=float, default=2.0, help="Seconds between attempts.")

    dl = sub.add_parser("docker-logs", help="Capture Docker logs and timeline.")
    dl.add_argument("--compose", required=True, help="Path to docker-compose.yml.")
    dl.add_argument("--browser-extra", action="store_true", help="Run via uv --extra test --extra browser-test.")

    ddl = sub.add_parser("docker-dump-logs", help="Print docker compose ps and service logs.")
    ddl.add_argument("--compose-dir", required=True, help="Directory holding docker-compose.yml.")
    ddl.add_argument("--service", action="append", required=True, dest="services", help="Service name.")

    dd = sub.add_parser("docker-smoke-down", help="Tear down Docker compose stack with volumes.")
    dd.add_argument("--compose", required=True, help="Path to docker-compose.yml.")
    dd.add_argument("--overlay", default="", help="Optional overlay flags.")

    sub.add_parser("verify-pages-outputs", help="Ensure generated Pages files exist and are non-empty.")
    sub.add_parser("align-render-receipts", help="Rewrite render_sources.toon receipts from vendor.lock.json.")
    sub.add_parser("follow-main-after", help="Follow-main after step: rebuild terminal.css, then align-render-receipts.")


    args = parser.parse_args(argv)
    if args.command == "public-resolver-smoke":
        return cmd_public_resolver_smoke()
    if args.command == "check-runtime-requirements":
        return cmd_check_runtime_requirements()
    if args.command == "runtime-build":
        return cmd_runtime_build(name=args.name, dockerfile=args.dockerfile, target=args.target, source_sha=args.source_sha)
    if args.command == "runtime-trust":
        return cmd_runtime_trust(name=args.name, trust_args=args.trust_args)
    if args.command == "check-galleria-imports":
        return cmd_check_galleria_imports()
    if args.command == "check-python-exact":
        return cmd_check_python_exact(expected=args.expected)
    if args.command == "docker-smoke-up":
        return cmd_docker_smoke_up(compose=args.compose, overlay=args.overlay, build_mode=args.build_mode)
    if args.command == "wait-health":
        return cmd_wait_health(urls=args.urls, attempts=args.attempts, sleep_seconds=args.sleep)
    if args.command == "docker-logs":
        return cmd_docker_logs(compose=args.compose, use_browser_extra=args.browser_extra)
    if args.command == "docker-dump-logs":
        return cmd_docker_dump_logs(compose_dir=args.compose_dir, services=args.services)
    if args.command == "docker-smoke-down":
        return cmd_docker_smoke_down(compose=args.compose, overlay=args.overlay)
    if args.command == "verify-pages-outputs":
        return cmd_verify_pages_outputs()
    if args.command == "align-render-receipts":
        return cmd_align_render_receipts()
    if args.command == "follow-main-after":
        return cmd_follow_main_after()
    raise SystemExit(2)


if __name__ == "__main__":
    raise SystemExit(main())
