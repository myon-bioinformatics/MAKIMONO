"""Strict ID selection for offline replay records, using the existing JSONL reader."""
from __future__ import annotations

import argparse
import fnmatch
import json
import sys
from pathlib import Path


def fixture_records(path, *, patterns=('*',), exclude=()):
    """Select record IDs with case-sensitive ORs, then exclusions.

    Validate the entire ledger, including unselected records, before replay.
    The canonical bounded reader rejects blank/malformed/duplicate-key JSON.
    No partial replay, implicit directory scan, or legacy JSON fallback.
    """
    from makimonolib.portable_summary_corpus import iter_jsonl

    if isinstance(patterns, str) or isinstance(exclude, str):
        raise TypeError('fixture rules must be sequences')
    patterns, exclude = tuple(patterns), tuple(exclude)
    if any(not isinstance(rule, str) or not rule for rule in patterns + exclude):
        raise ValueError('fixture rules must be nonempty strings')
    source = Path(path)
    if source.suffix != '.jsonl':
        raise ValueError('fixtures must be a JSONL file')
    seen, selected = set(), []
    for record in iter_jsonl(source):
        ident = record.get('id')
        if not isinstance(ident, str) or not ident.strip() or ident in seen:
            raise ValueError('fixture IDs must be nonempty and unique')
        seen.add(ident)
        if (any(fnmatch.fnmatchcase(ident, rule) for rule in patterns)
                and not any(fnmatch.fnmatchcase(ident, rule) for rule in exclude)):
            selected.append(record)
    if not selected:
        raise FileNotFoundError(f'no selected JSONL records in {source}')
    return sorted(selected, key=lambda record: record['id'])


def selection_arguments(parser):
    parser.add_argument('--case', action='append', help='fixture ID glob; repeat for OR')
    parser.add_argument('--exclude', action='append', help='exclude fixture ID glob')
    parser.add_argument('--list', action='store_true', help='list selected IDs without replaying or writing an audit')


def list_selection(args):
    if args.out:
        raise ValueError('--list cannot be combined with --out')
    records = fixture_records(args.fixtures, patterns=args.case or ('*',), exclude=args.exclude or ())
    print(json.dumps({'cases': [row['id'] for row in records]}))


def write_audit(path, audits, keys):
    """Write comparison-only audit JSONL (only ``keys`` of each audit), replacing an earlier file."""
    from makimonolib.mock_common import append_jsonl

    path = Path(path)
    if path.exists():
        path.unlink()
    for audit in audits:
        append_jsonl(path, {key: audit.get(key) for key in keys})
    return path


def replay_main(argv, *, prog, fixtures, replay):
    """The offline ``replay`` CLI: ``replay(args)`` judges the selected fixtures (writing ``--out``) and returns
    ``(payload, ok)``; the payload is printed as JSON, exit 0 when ok, 1 when not, 2 on a usage or input error."""
    parser = argparse.ArgumentParser(prog=prog)
    sub = parser.add_subparsers(dest="cmd")
    command = sub.add_parser("replay", help="judge shipped fixtures offline and write audit JSONL")
    command.add_argument("--fixtures", default=str(fixtures))
    command.add_argument("--out", default="")
    selection_arguments(command)
    args = parser.parse_args(argv)
    if args.cmd != "replay":
        parser.print_help()
        return 2
    try:
        if args.list:
            list_selection(args)
            return 0
        payload, ok = replay(args)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if ok else 1
    except (OSError, ValueError) as error:
        print(f'error: {error}', file=sys.stderr)
        return 2
