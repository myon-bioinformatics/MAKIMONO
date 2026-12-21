"""Small AST mutation tester for makimonolib/char_compress.py.

Each mutant runs the existing tests against a private source file in a fresh
Python process. The real checkout and its bytecode are never rewritten.
Usage: ``uv run --with tiktoken --extra test python
scripts/mutate_char_compress.py --workers 2``. Exit 1 for survivors and 2
for incomplete/invalid test evidence.
"""
from __future__ import annotations

import argparse, ast, copy, os, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "makimonolib/char_compress.py"
TEST = "tests/test_char_compress.py"
SWAP = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt,
        ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Is: ast.IsNot, ast.IsNot: ast.Is,
        ast.In: ast.NotIn, ast.NotIn: ast.In}


def _skipped(tree: ast.AST, source: str) -> set[int]:
    """Docstrings and ``# pragma: no cover`` lines are not behaviour."""
    lines = source.splitlines()
    skip = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
            and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
    for n in ast.walk(tree):
        if "pragma: no cover" in lines[getattr(n, "lineno", 1) - 1]:
            skip.add(id(n))
    return skip


def mutants(tree: ast.AST, source: str):
    """Yield (description, mutated tree)."""
    skip = _skipped(tree, source)
    nodes = list(ast.walk(tree))
    for i, node in enumerate(nodes):
        if id(node) in skip:
            continue
        def variant(fn, desc):
            new = copy.deepcopy(tree)
            target = list(ast.walk(new))[i]
            if fn(target) is not False:
                yield f"L{getattr(node, 'lineno', '?')}: {desc}", new
        if isinstance(node, ast.Compare):
            for k, op in enumerate(node.ops):
                if type(op) in SWAP:
                    yield from variant(lambda t, k=k: t.ops.__setitem__(k, SWAP[type(t.ops[k])]()),
                                       f"{type(op).__name__}->{SWAP[type(op)].__name__}")
        elif isinstance(node, ast.BoolOp):
            other = ast.Or if isinstance(node.op, ast.And) else ast.And
            yield from variant(lambda t, o=other: setattr(t, "op", o()), "and<->or")
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            yield from variant(lambda t: setattr(t, "op", ast.UAdd()), "drop not")
        elif isinstance(node, ast.Constant) and not isinstance(node.value, bool):
            if isinstance(node.value, int):
                yield from variant(lambda t: setattr(t, "value", t.value + 1), "int+1")
            elif isinstance(node.value, str) and node.value:
                yield from variant(lambda t: setattr(t, "value", t.value + "Z"), "str+Z")
        elif isinstance(node, ast.Constant) and isinstance(node.value, bool):
            yield from variant(lambda t: setattr(t, "value", not t.value), "flip bool")
        elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub)):
            other = ast.Sub if isinstance(node.op, ast.Add) else ast.Add
            yield from variant(lambda t, o=other: setattr(t, "op", o()), "+<->-")


def mutant_source(tree: ast.Module) -> str:
    """Only score the intended mutation, even on Python with unparser bugs."""
    code = ast.unparse(tree)
    try:
        reparsed = ast.parse(code)
    except SyntaxError as exc:
        raise ValueError("ast.unparse produced invalid mutant source") from exc
    if ast.dump(reparsed) != ast.dump(tree):
        raise ValueError("ast.unparse changed the mutant's syntax tree")
    return code


# Load the mutant under its one real import name, in the child only. Its
# package, test files and conftest still come from the original checkout.
_CHILD = """
import importlib.util
import sys
import makimonolib
spec = importlib.util.spec_from_file_location("makimonolib.char_compress", sys.argv[1])
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
makimonolib.char_compress = module
spec.loader.exec_module(module)
import pytest
raise SystemExit(pytest.main(sys.argv[2:]))
"""


def _receipt(result, junit, baseline=None):
    """Do not count a runner/collection failure or skipped coverage as a kill."""
    if result.timed_out or result.output_limited or result.returncode not in (0, 1):
        return "ERROR", (), f"incomplete pytest (exit={result.returncode}, timeout={result.timed_out})"
    try:
        cases = ET.parse(junit).getroot().findall(".//testcase")
    except (OSError, ET.ParseError) as exc:
        return "ERROR", (), f"invalid JUnit: {exc}"
    observations = tuple(
        (case.get("classname"), case.get("name"),
         "error" if case.find("error") is not None else
         "failed" if case.find("failure") is not None else
         "skipped" if case.find("skipped") is not None else "passed")
        for case in cases
    )
    identities = [row[:2] for row in observations]
    if (not observations or any(not all(identity) for identity in identities)
            or len(set(identities)) != len(identities)
            or any(row[2] == "error" for row in observations)):
        return "ERROR", observations, "empty, ambiguous or erroneous test evidence"
    if result.returncode == 1 and any(row[2] == "failed" for row in observations):
        # This runner uses pytest -x: only the exact baseline prefix may end
        # in one newly failing call. A skipped or missing earlier case is not a kill.
        if (baseline is None or observations[-1][2] != "failed"
                or observations[:-1] != baseline[:len(observations) - 1]
                or len(observations) > len(baseline)
                or (*observations[-1][:2], "passed") != baseline[len(observations) - 1]):
            return "ERROR", observations, "failure is not the first changed outcome of the baseline prefix"
        return "KILLED", observations, ""
    if result.returncode == 0 and any(row[2] == "passed" for row in observations):
        if any(row[2] == "failed" for row in observations):
            return "ERROR", observations, "JUnit contradicts pytest exit"
        if baseline is not None and observations != baseline:
            return "ERROR", observations, "test names or skip/pass coverage differ from baseline"
        return "SURVIVED", observations, ""
    return "ERROR", observations, "pytest exit and JUnit disagree"


def evaluate(cli, source: Path, junit: Path, baseline=None):
    command = cli.Command((sys.executable, "-B", "-c", _CHILD, str(source),
                           "-x", "-q", "-p", "no:cacheprovider",
                           "--junitxml", str(junit), TEST))
    try:
        result = cli.run_command(command, cwd=ROOT, timeout=120,
                                 env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    except OSError as exc:
        return "ERROR", (), str(exc)
    verdict, observations, detail = _receipt(result, junit, baseline)
    if verdict == "ERROR":
        detail += "\n" + (result.stdout + "\n" + result.stderr)[-2000:]
    return verdict, observations, detail


def run_mutants(cli, variants, *, workers, baseline):
    """Bound the independent child processes; return results in input order."""
    with tempfile.TemporaryDirectory(prefix="makimono-mutations-") as directory:
        root = Path(directory)

        def run(item):
            index, (description, code) = item
            trial = root / str(index)
            trial.mkdir()
            source = trial / TARGET.name
            source.write_text(code, encoding="utf-8")
            verdict, _, detail = evaluate(cli, source, trial / "junit.xml", baseline)
            return description, verdict, detail

        with ThreadPoolExecutor(max_workers=workers) as executor:
            return list(executor.map(run, enumerate(variants)))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--workers", type=int, choices=range(1, 5),
                        default=min(2, os.cpu_count() or 1),
                        help="simultaneous isolated pytest children (default: up to 2)")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT))
    from makimonolib.vendor_support import load_cli_args

    cli = load_cli_args()
    with tempfile.TemporaryDirectory(prefix="makimono-mutation-baseline-") as directory:
        verdict, baseline, detail = evaluate(cli, TARGET, Path(directory) / "junit.xml")
    if verdict != "SURVIVED":
        print("BASELINE ERROR", detail or verdict)
        return 2

    original = TARGET.read_text(encoding="utf-8")
    tree = ast.parse(original)
    original_ast = ast.dump(tree)
    variants = [(desc, mutant_source(new)) for desc, new in mutants(tree, original)
                if ast.dump(new) != original_ast]
    if not variants:
        print("ERROR no effective mutation candidates")
        return 2
    results = run_mutants(cli, variants, workers=args.workers, baseline=baseline)
    killed = sum(verdict == "KILLED" for _, verdict, _ in results)
    survived = sum(verdict == "SURVIVED" for _, verdict, _ in results)
    errors = len(results) - killed - survived
    print(f"mutants={len(results)} killed={killed} survived={survived} errors={errors}")
    for desc, verdict, detail in results:
        if verdict != "KILLED":
            print(verdict, desc, detail)
    return 2 if errors else 1 if survived else 0


if __name__ == "__main__":
    raise SystemExit(main())

