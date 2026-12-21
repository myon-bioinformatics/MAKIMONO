"""Regression for isolated AST mutation runs, using the real char tests."""
from __future__ import annotations

import ast
import importlib.util
from pathlib import Path
from types import SimpleNamespace

from makimonolib.vendor_support import load_cli_args

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/mutate_char_compress.py"
spec = importlib.util.spec_from_file_location("mutation_runner", SCRIPT)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def test_real_mutations_are_isolated_and_deterministic(tmp_path):
    original = runner.TARGET.read_bytes()
    cli = load_cli_args()
    verdict, baseline, detail = runner.evaluate(cli, runner.TARGET, tmp_path / "baseline.xml")
    assert verdict == "SURVIVED", detail
    source = original.decode("utf-8")
    tree = ast.parse(source)
    variants = [
        ("unchanged", source),
        ("broken import", "raise RuntimeError('broken mutation')"),
    ]
    # The inverse of the named percent replacement has a direct regression.
    percent = next((desc, runner.mutant_source(mutant))
                   for desc, mutant in runner.mutants(tree, source)
                   if "str+Z" in desc and "percentZ" in runner.mutant_source(mutant))
    variants.append(percent)
    serial = runner.run_mutants(cli, variants, workers=1, baseline=baseline)
    parallel = runner.run_mutants(cli, variants, workers=2, baseline=baseline)
    assert [(desc, outcome) for desc, outcome, _ in serial] == [
        (desc, outcome) for desc, outcome, _ in parallel
    ]
    assert [outcome for _, outcome, _ in parallel] == ["SURVIVED", "ERROR", "KILLED"]
    assert runner.TARGET.read_bytes() == original


def test_invalid_receipts_are_not_killed(tmp_path):
    result = SimpleNamespace(returncode=1, timed_out=False, output_limited=False)
    junit = tmp_path / "junit.xml"
    assert runner._receipt(result, junit)[0] == "ERROR"
    junit.write_text('<testsuite><testcase name="x"><error/></testcase></testsuite>')
    assert runner._receipt(result, junit)[0] == "ERROR"
    junit.write_text('<testsuite><testcase name="x"><failure/></testcase></testsuite>')
    assert runner._receipt(result, junit)[0] == "ERROR"
    junit.write_text('<testsuite><testcase classname="t" name="x"><failure/></testcase></testsuite>')
    assert runner._receipt(result, junit, (("t", "x", "passed"),))[0] == "KILLED"
    result.returncode = 0
    junit.write_text('<testsuite><testcase name="x"/></testsuite>')
    assert runner._receipt(result, junit, ((None, "y", "passed"),))[0] == "ERROR"
    result.timed_out = True
    assert runner._receipt(result, junit)[0] == "ERROR"


def test_fail_fast_receipt_must_match_baseline_prefix(tmp_path):
    result = SimpleNamespace(returncode=1, timed_out=False, output_limited=False)
    junit = tmp_path / "junit.xml"
    baseline = (("t", "a", "passed"), ("t", "b", "skipped"),
                ("t", "c", "passed"), ("t", "d", "passed"))
    cases = [
        ([("a", "failure")], "KILLED"),
        ([("a", ""), ("b", "skipped"), ("c", "failure")], "KILLED"),
        ([("c", "failure")], "ERROR"),
        ([("b", "skipped"), ("a", ""), ("c", "failure")], "ERROR"),
        ([("a", ""), ("a", ""), ("c", "failure")], "ERROR"),
        ([("a", "failure"), ("b", "skipped"), ("c", "")], "ERROR"),
        ([("a", "failure"), ("b", "skipped"), ("c", "failure")], "ERROR"),
    ]
    for rows, expected in cases:
        junit.write_text("<testsuite>" + "".join(
            f'<testcase classname="t" name="{name}">' +
            (f"<{outcome}/>" if outcome else "") + "</testcase>"
            for name, outcome in rows) + "</testsuite>")
        assert runner._receipt(result, junit, baseline)[0] == expected, rows


def test_empty_effective_campaign_is_error(monkeypatch, capsys):
    monkeypatch.setattr(runner.sys, "argv", [str(SCRIPT), "--workers", "1"])
    monkeypatch.setattr(runner, "evaluate", lambda *a, **k:
                        ("SURVIVED", (("t", "a", "passed"),), ""))
    monkeypatch.setattr(runner, "mutants", lambda *a: iter(()))

    def unexpected(*args, **kwargs):
        raise AssertionError("empty campaign must not run workers")

    monkeypatch.setattr(runner, "run_mutants", unexpected)
    assert runner.main() == 2
    assert "no effective mutation candidates" in capsys.readouterr().out
