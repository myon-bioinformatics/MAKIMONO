"""Fleet contracts through the parent's shared checks (vendor/fleet_check.py): the vendor lock, parent pins,
vendor wiring in CI and the dependency profiles of the small CI lanes."""
from __future__ import annotations
import importlib.util
import sys
from pathlib import Path
import unittest

import json, re, tomllib
from importlib.metadata import entry_points

import pytest
import yaml


from makimonolib.vendor_support import load_cli_args


fleet = load_cli_args().load_vendored("makimono_fleet_check", Path(__file__).resolve().parents[1] / "vendor/fleet_check.py")

ROOT = fleet.repo_root(__file__)
PARENT_WORKFLOW_PINS = {"main", "88f471ce210cf719a187fdcee9cd444bfea007ec"}  # 🔁 own sources follow main; Chromium uses reviewed immutable provider
ACCEPTED = {"vendor/fleet_check.py"}  # 🔁 locked destinations; they follow main


# ═══ · vendor lock and parent pins (fleet_check) ════════════════════════════════════════════════════════════

def test_vendor_lock_matches_checked_in_bytes() -> None:
    # Every row, parent tools included: full-SHA ref == commit, blob_sha and sha256 of the placed bytes.
    assert set(json.loads((ROOT / "vendor.lock.json").read_text(encoding="utf-8"))) == {"schema", "files"}
    rows = fleet.check_lock(ROOT)
    assert (rows["vendor/fleet_check.py"]["repository"], rows["vendor/fleet_check.py"]["source"]) == (fleet.PARENT, "tools/fleet_check.py")

def test_every_vendor_locked_destination_is_text_pinned():
    # 🪟 A Windows checkout must not CRLF-rewrite a digest-pinned vendor copy:
    # every vendor.lock.json destination is covered by a `-text` rule in
    # .gitattributes, the ones outside vendor/ included.
    import fnmatch
    rules = [line.split() for line in (ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines()
             if line.strip() and not line.startswith("#")]
    patterns = [pattern for pattern, *attrs in rules if "-text" in attrs]
    destinations = [entry["destination"] for entry in
                    json.loads((ROOT / "vendor.lock.json").read_text(encoding="utf-8"))["files"]]
    uncovered = [path for path in destinations
                 if not any(fnmatch.fnmatch(path, pattern)
                            or fnmatch.fnmatch(path, pattern.removesuffix("/**") + "/*")
                            for pattern in patterns)]
    assert uncovered == [], uncovered


def test_parent_workflow_references_use_reviewed_rollout_commit():
    # Local rollout contract; adopted vendor locks are deliberately independent.
    pins = fleet.parent_refs(ROOT, skip=(".vendor-sync-tools",))
    assert pins, "shared parent references must remain observable"
    assert set(pins) == PARENT_WORKFLOW_PINS, pins


def test_pysaiyanweboo_is_one_pin_and_not_vendored():
    """📦 The pages group and the test extra pin the same PySaiyanWeBoo commit; no vendored copy drifts beside them."""
    import tomllib

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    pins = [d for d in project["project"]["optional-dependencies"]["test"] if d.startswith("pysaiyanweboo @")]
    assert pins == project["dependency-groups"]["pages"], pins


# ═══ · retired vendor refs ════════════════════════════════════════════════════════════
# Retired upstream source paths must not remain in the vendor lock.

def test_ironmate_sources_are_not_locked_anymore():
    # 📜 Only Ironmate's TOON reader (and its LICENSE) is locked; the retired metadata generator stays out.
    entries = json.loads((ROOT / "vendor.lock.json").read_text(encoding="utf-8"))["files"]
    ironmate = {e["source"] for e in entries if e["repository"] == "myon-bioinformatics/Ironmate"}
    assert ironmate == {"ironlib/json_structure.py", "LICENSE"}


# ═══ · vendor automation ════════════════════════════════════════════════════════════
# Regression checks for vendor.lock.json CI wiring.

WORKFLOW = ROOT / ".github/workflows/ci.yml"
VENDOR_SYNC_PIN = "main"  # 🔁 own sources follow main (2026-11-28)


def _workflow():
    return yaml.load(WORKFLOW.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def test_vendor_lock_lists_expected_sources():
    lock = json.loads((ROOT / "vendor.lock.json").read_text(encoding="utf-8"))
    expected = {
        ("myon-bioinformatics/ascii_artist", "ascii_artist.py", "vendor/ascii_artist.py"),
        ("myon-bioinformatics/myon-bioinformatics", "tools/gh_ops.py", "vendor/gh_ops.py"),
        ("myon-bioinformatics/myon-bioinformatics", "tools/vendor_fleet_plan.py", "vendor/vendor_fleet_plan.py"),
        ("myon-bioinformatics/markdown", "markdown.py", "vendor/markdown.py"),
        ("myon-bioinformatics/ascii_artist", "LICENSE", "vendor/ascii_artist-LICENSE"),
        ("myon-bioinformatics/markdown", "LICENSE", "vendor/markdown-LICENSE"),
        ("myon-bioinformatics/myon-bioinformatics", "LICENSE", "vendor/myon-bioinformatics-LICENSE"),
        ("myon-bioinformatics/gh_identity", "gh_identity.py", "vendor/gh_identity.py"),
        ("myon-bioinformatics/gh_identity", "LICENSE", "vendor/gh_identity-LICENSE"),
        (fleet.PARENT, "tools/fleet_check.py", "vendor/fleet_check.py"),
        (fleet.PARENT, "templates/agents/MAKIMONO.md", "AGENTS.md"),
        ("myon-bioinformatics/cli_args", "cli_args.py", "vendor/cli_args.py"),
        ("myon-bioinformatics/cli_args", "LICENSE", "vendor/cli_args-LICENSE"),
        ("myon-bioinformatics/TalkCompress", "shared/llama_tokenizer.py", "makimonolib/_llama_tokenizer.py"),
        ("myon-bioinformatics/TalkCompress", "LICENSE", "makimonolib/_llama_tokenizer-LICENSE"),
        ("myon-bioinformatics/CaChereCyCle", "cccc.py", "makimonolib/_cacherecycle.py"),
        ("myon-bioinformatics/CaChereCyCle", "LICENSE", "makimonolib/_cacherecycle-LICENSE"),
        ("myon-bioinformatics/SakAnalytics", "sakalib/team_season.sql", "tests/fixtures/team_season.sql"),
        ("myon-bioinformatics/SakAnalytics", "LICENSE", "vendor/SakAnalytics-LICENSE"),
        ("myon-bioinformatics/PySaiyanWeBoo", "tests/fixtures/source/ditto.json", "fixtures/pokeapi/ditto.json"),
        ("myon-bioinformatics/PySaiyanWeBoo", "tests/fixtures/source/pokeapi.spec.toon", "fixtures/pokeapi/pokeapi.spec.toon"),
        (fleet.PARENT, "tests/fixtures/lean/lean-toolchain", "formal/lean-toolchain"),
        ("myon-bioinformatics/Ironmate", "ironlib/json_structure.py", "vendor/ironmate/ironlib/json_structure.py"),
        ("myon-bioinformatics/Ironmate", "LICENSE", "vendor/Ironmate-LICENSE"),
        *(("toon-format/toon-python", f"src/toon_format/{name}", f"vendor/ironmate/toon_format/{name}")
          for name in ("__init__.py", "_api.py", "_decoder.py", "_encoder.py", "_errors.py", "_text.py")),
        ("toon-format/toon-python", "LICENSE", "vendor/ironmate/toon_format/LICENSE"),
    }
    actual = {(e["repository"], e["source"], e["destination"]) for e in lock["files"]}
    assert actual == expected


def test_ci_verifies_vendor_lock_without_auto_update_jobs():
    ci = _workflow()
    assert {"push", "pull_request"} <= set(ci["on"])
    assert "workflow_dispatch" not in ci["on"]
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "vendor_sync.py promote" not in text
    assert "vendor_sync.py update" not in text
    assert "sync_vendor_provenance" not in text
    assert "resolve-vendor" not in text
    assert "test-locked" not in text

    vendor_job = ci["jobs"]["vendor-locked"]
    test_job = ci["jobs"]["test"]
    assert vendor_job["permissions"] == test_job["permissions"] == {"contents": "read"}
    assert "continue-on-error" not in vendor_job
    # Check independent snapshots in parallel and join both outcomes for evidence.
    assert vendor_job["needs"] == test_job["needs"] == "changes"
    assert vendor_job["if"] == test_job["if"] == "needs.changes.outputs.product_changed == 'true'"
    assert "continue-on-error" not in test_job
    collector = ci["jobs"]["failure-identity"]
    assert {"vendor-locked", "test"} <= set(collector["needs"])
    assert "contains(needs.*.result, 'failure')" in collector["if"]
    for job, enabled in ((vendor_job, "false"), (test_job, "true")):
        setup, = [s for s in job["steps"] if s.get("uses", "").startswith("astral-sh/setup-uv@")]
        assert setup["with"]["enable-cache"] == enabled

    # Classify the two acquisitions by their purpose and exact checkout path.
    checkouts = [
        step["with"]
        for job in (vendor_job, test_job)
        for step in job["steps"]
        if step.get("with", {}).get("repository") == fleet.PARENT
    ]
    assert [(row["path"], row["ref"]) for row in checkouts] == [
        (".vendor-sync-tools", VENDOR_SYNC_PIN), (".js-adopt-provider", VENDOR_SYNC_PIN),
    ]
    assert checkouts[1]["sparse-checkout"].splitlines() == [
        "tools/js_adopt.py", "tools/repo_cli.py", "vendor/cli_args.py",
    ]
    assert checkouts[1]["persist-credentials"] == "false"

    vendor_commands = [step.get("run", "") for step in vendor_job["steps"]]
    assert not any("vendor_sync.py check" in command for command in vendor_commands)
    assert [command for command in vendor_commands if "vendor_sync.py recreate" in command] == [
        "python -S .vendor-sync-tools/tools/vendor_sync.py recreate --manifest vendor.lock.json"
    ]
    assert not any("vendor_sync.py" in step.get("run", "") for step in test_job["steps"])
    assert any(
        step.get("run", "").endswith(" -- uv run --locked --extra test ${{ matrix.python-version == '3.15' && '--extra browser-test' || '' }} pytest -q ${{ matrix.lane && format('tests/test_{0}.py', matrix.lane) || '' }} ${{ matrix.select }} --junitxml=reports/pytest.xml")  # 🐺 watched by the sentinel, same command
        for step in test_job["steps"]
    )


@pytest.mark.parametrize("path", ["scripts/sync_vendor_provenance.py"])
def test_removed_local_vendor_provenance_helpers(path):
    assert not (ROOT / path).is_file()


def _assert_sentinel_gate(job):
    # 🐺 Err-o-RoadRunner watches each row's one pytest run; 🎭 NagoyAction gates the declared propositions on its observation.
    # The parent's shared action holds the provider list, the role-report arguments and the artifact settings (its own test pins them).
    # Not junit-python-*-node-*: the collector's expected reports and artifact pattern stay exact.
    suite = ("uv run --locked --extra test ${{ matrix.python-version == '3.15' && '--extra browser-test' || '' }} pytest -q "
             "${{ matrix.lane && format('tests/test_{0}.py', matrix.lane) || '' }} ${{ matrix.select }} --junitxml=reports/pytest.xml")
    suffix = "${{ matrix.lane && format('-{0}', matrix.lane) || '' }}${{ matrix.part && format('-{0}', matrix.part) || '' }}"
    wired = fleet.sentinel_gate(job, suite, timeout=900, silence=300, deps=".sentinel-deps", observation="reports/sentinel",
                                junit="reports/pytest.xml", lane="python-${{ matrix.python-version }}" + suffix, runner="python -S")
    # 🔁 Fetch (follows main) → Test → Gate in a row, and no other use of the shared action.
    assert "\n      - ".join(wired.values()) in job and job.count(".github/actions/sentinel@") == 2
    assert [step.splitlines()[0] for step in wired.values()] == [
        "name: Fetch the sentinel and its gate providers", "name: Test", "name: Gate and preserve the suite observation"]
    body = yaml.safe_load(job)
    steps = body["steps"]
    run = next(i for i, step in enumerate(steps) if step.get("name") == "Test")
    assert set(steps[run]) == {"name", "env", "run"} and body["timeout-minutes"] == 30
    raw = next(step for step in steps[run + 2:] if step.get("name") == "Preserve raw Python JUnit")
    assert raw["if"] == "always()" and raw["with"]["path"] == "reports/pytest.xml"


def test_suite_runs_under_the_sentinel_and_its_propositions_gate_the_job():
    job = fleet.workflow_job(ROOT, "test")
    _assert_sentinel_gate(job)
    assert ".sentinel-deps/" in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    gate_if = ("      - name: Gate and preserve the suite observation\n"
               "        if: ${{ !cancelled() && hashFiles('reports/sentinel/sentinel-facts.json') != '' }}")
    for old, new in (
            (' --require "not_hung=hung == false"', ""),
            ("run --timeout 900 --summary", "run --timeout 900 --summary --exit-mode signal"),
            (gate_if, gate_if + "\n        continue-on-error: true"),
            (gate_if, gate_if.replace("!cancelled() && ", "")),
            ("observation: reports/sentinel\n", "observation: reports/other\n"),
            ("stage: gate\n          path: .sentinel-deps\n", "stage: gate\n          path: build/sentinel-deps\n"),
            ("/attempt-${{ github.run_attempt }}/", "/"),
            ("artifact: sentinel-python-${{ matrix.python-version }}", "artifact: junit-python-${{ matrix.python-version }}-node-sentinel"),
            ("--junitxml=reports/pytest.xml\n", "--junitxml=reports/pytest.xml || true\n"),
            ("actions/sentinel@main\n        with:\n          stage: fetch", "actions/sentinel@v1\n        with:\n          stage: fetch"),
            ("actions/sentinel@main\n        with:\n          stage: gate", "actions/sentinel@v1\n        with:\n          stage: gate"),
            ("          stage: fetch\n          path: .sentinel-deps\n", "          stage: fetch\n")):
        mutated = job.replace(old, new)
        assert mutated != job, old
        with pytest.raises(AssertionError):
            _assert_sentinel_gate(mutated)


# ═══ · vendor staging ════════════════════════════════════════════════════════════
# Vendor evidence staging was removed when vendor.lock.json became the sole record.

def test_workflows_no_longer_invoke_vendor_stage():
    for workflow in (ROOT / ".github/workflows").glob("*.yml"):
        text = workflow.read_text(encoding="utf-8")
        assert "Stage canonical vendor evidence" not in text
        assert "vendor_stage.py" not in text
        assert "vendor-promotion.json" not in text


# ═══ · stdlib-only lane profile ════════════════════════════════════════════════════════════
# Keep stdlib-only CI lanes small without dropping their existing plugins.

def test_archive_group_keeps_runner_and_existing_plugins() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    group = project["dependency-groups"]["ci-stdlib"]
    names = {re.split(r"[<>=!~;\[]", requirement, maxsplit=1)[0] for requirement in group}
    assert names == {"pytest", "pytest-asyncio", "anyio", "platformdirs"}
    assert "ci-stdlib" not in project["tool"]["uv"].get("default-groups", ["dev"])
    # The archive never installs the server; the full test extra explicitly opts in.
    assert project["project"]["dependencies"] == []
    extras = project["project"]["optional-dependencies"]
    assert extras["mcp"] == ["fastmcp>=4.1.3", "mcp>=2.3.0", "pydantic>=2.14.1"]
    assert "makimono[mcp]" in extras["test"]


def test_existing_pytest_plugins_are_available() -> None:
    plugins = {entry.value for entry in entry_points(group="pytest11")}
    assert {"pytest_asyncio.plugin", "anyio.pytest_plugin", "platformdirs.pytest_plugin"} <= plugins


def test_archive_workflow_selects_only_group_without_shadowing_source() -> None:
    workflow = (ROOT / ".github/workflows/jsonl-archive.yml").read_text(encoding="utf-8")
    assert "uv run --locked --only-group ci-stdlib --exact pytest -q tests/test_jsonl_log_archive.py" in workflow
    assert "PYTHONPATH: ." in workflow
    assert "uv run --no-project python -S makimonolib/jsonl_log_archive.py --help" in workflow
    assert "PYTEST_DISABLE_PLUGIN_AUTOLOAD" not in workflow
    # Both PR and main-push path filters must exercise future group/lock changes.
    for path in ("pyproject.toml", "uv.lock", "tests/test_fleet.py"):
        assert workflow.count(f"      - {path}\n") == 2


def test_main_ci_runs_the_wikipedia_mcp_deno_checks_once() -> None:
    workflows = ROOT / ".github/workflows"
    workflow = (workflows / "ci.yml").read_text(encoding="utf-8")
    test = workflow.split("\n  test:\n", 1)[1].split("\n  actionlint:\n", 1)[0]
    assert test.count("uses: denoland/setup-deno@") == 1
    assert "          uv run --locked --extra test ${{ matrix.python-version == '3.15' && '--extra browser-test' || '' }} pytest -q ${{ matrix.lane && format('tests/test_{0}.py', matrix.lane) || '' }} ${{ matrix.select }} --junitxml=reports/pytest.xml\n" in test  # the last folded line of the sentinel-wrapped run
    for command in ("deno check deploy/wikipedia-mcp/main.ts",
                    "deno test --allow-env --allow-read deploy/wikipedia-mcp"):
        assert test.count(
            "if: ${{ !cancelled() && steps.deno.outcome == 'success' && matrix.python-version == '3.12.16' && matrix.lane == '' }}\n"
            f"        run: {command}\n"
        ) == 1
    assert "chat-stub" not in workflow                                  # 🧹 the Deno chat stub retired with the stubs layer
    assert "pull_request:\n  push:\n    branches: [main]" in workflow
    assert "uses: myon-bioinformatics/myon-bioinformatics/.github/workflows/reusable-change-detection.yml@main" in workflow


# ═══ · screenshot lane profile ════════════════════════════════════════════════════════════
# The screenshot job keeps its real browser while omitting unrelated servers.

def test_screenshot_group_is_optional_and_reuses_locked_browser():
    project = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding="utf-8"))
    group = project['dependency-groups']['ci-wiki-screenshot']
    assert group == project['project']['optional-dependencies']['browser-test']
    assert group == ['playwright>=1.66.1']
    defaults = project['tool']['uv'].get('default-groups', ['dev'])
    assert isinstance(defaults, list)
    assert all(isinstance(group, str) for group in defaults)
    assert 'ci-wiki-screenshot' not in defaults
    lock = tomllib.loads((ROOT / 'uv.lock').read_text(encoding="utf-8"))
    package = next(p for p in lock['package'] if p['name'] == 'makimono')
    assert package['dev-dependencies']['ci-wiki-screenshot'] == [{'name': 'playwright'}]
    assert not package.get('dependencies')
    mcp_names = {item['name'] for item in package['optional-dependencies']['mcp']}
    assert mcp_names == {'fastmcp', 'mcp', 'pydantic'}
    assert mcp_names <= {item['name'] for item in package['optional-dependencies']['test']}


def test_all_screenshot_commands_use_the_same_exact_group():
    workflow = (ROOT / '.github/workflows/wikipedia-article-screenshot.yml').read_text(encoding="utf-8")
    prefix = 'uv run --locked --only-group ci-wiki-screenshot --exact '
    commands = [line.strip().removeprefix('run: ') for line in workflow.splitlines()
                if line.strip().startswith('run: ')]
    jobs = yaml.safe_load(workflow)['jobs']
    assert len(jobs) == 1
    setup = [step for step in next(iter(jobs.values()))['steps']
             if step.get('uses', '').startswith(
                 f'{fleet.PARENT}/.github/actions/setup-chromium@')]
    assert len(setup) == 1
    assert setup[0]['with']['cli'] == prefix + 'playwright'
    assert setup[0]['with'].get('profile', 'shell') == 'shell'
    assert commands == [
        prefix + 'python scripts/wikipedia_article_screenshot.py --out test-results/wiki-screenshots',
    ]
    assert "workflow_dispatch" not in workflow and "--live" not in workflow
    assert 'MAKIMONO_WIKIPEDIA_FIXTURE: ${{ github.workspace }}/fixtures/wikipedia/exampleville_extract.json' in workflow
    assert 'MAKIMONO_LIVE_WIKIPEDIA' not in workflow
    assert 'if: always()' in workflow
    assert 'if-no-files-found: error' in workflow
    for path in ['pyproject.toml', 'uv.lock', 'tests/test_fleet.py']:
        assert f'      - "{path}"' in workflow
    # The script supplies the same source tree without installing the server package.
    script = (ROOT / 'scripts/wikipedia_article_screenshot.py').read_text(encoding="utf-8")
    assert 'sys.path.insert(0, str(ROOT))' in script
    assert '"--full-page"' in script
    assert 'wiki-title-entered.png' in script and 'wiki-heading-selected.png' in script


# 🧰 Scripts: 📝 each one describes itself and ⌨️ one that reads sys.argv declares its arguments (argparse /
# cli_args). Read with ast, never run; the portfolio's script catalog reads the same facts.

class ScriptsDescribeThemselves(unittest.TestCase):
    def test_every_script_has_a_description_and_declared_arguments(self):
        fleet.check_scripts(fleet.repo_root(__file__))

    def test_no_top_level_vendor_package_imports(self):
        # 📦 vendored modules load by path under a repo-unique name (cli_args README: Loading a vendored copy)
        self.assertEqual(fleet.check_no_vendor_package_imports(ROOT), [])

    def test_pull_request_ci_stays_quick(self):
        # ⏱ push limited to branches, superseded PR runs cancelled, every job timed (fleet_check.check_ci)
        fleet.check_ci(fleet.repo_root(__file__))

def test_browser_module_lanes_partition_actual_pytest_collection():
    """Every collected node belongs to exactly one opt-in real-browser lane."""
    import shlex

    ci = _workflow()["jobs"]
    rows = [row for row in ci["test"]["strategy"]["matrix"]["include"]
            if row.get("lane") == "browser_modules"]
    assert {row["part"] for row in rows} == {"real", "rest", "native", "engines"}
    assert len(rows) == 4
    cli = load_cli_args()

    def collect(arguments):
        result = cli.run_command(cli.Command([
            sys.executable, "-m", "pytest", "--collect-only", "-q",
            "tests/test_browser_modules.py", *arguments,
        ]), cwd=ROOT, check=True, capture=True, timeout=60)
        nodes = {line.strip() for line in result.stdout.splitlines()
                 if line.startswith("tests/test_browser_modules.py::")}
        assert nodes, result.stdout
        return nodes

    all_nodes = collect([])
    seen = set()
    for row in rows:
        nodes = collect(shlex.split(row["select"]))
        assert not seen & nodes
        seen.update(nodes)
        report = (f'junit-python-{row["python-version"]}-node-{row["node-version"]}'
                  f'-browser_modules-{row["part"]}/pytest.xml')
        assert report in ci["failure-identity"]["with"]["expected-reports"]
    assert seen == all_nodes
