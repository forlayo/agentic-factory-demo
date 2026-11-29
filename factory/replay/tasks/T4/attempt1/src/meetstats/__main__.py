"""Command line: python -m meetstats report <path-to-csv> (spec 001, AC-6, AC-7)."""
from __future__ import annotations

import sys
from pathlib import Path

from meetstats.report import render_report
from meetstats.sessions import load_sessions

USAGE = "usage: python -m meetstats report <path-to-csv>"


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2 or args[0] != "report":
        print(USAGE, file=sys.stderr)
        return 2
    if not Path(args[1]).is_file():
        print(f"error: file not found: {args[1]}", file=sys.stderr)
        return 2
    try:
        sessions, skipped = load_sessions(args[1])
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    sys.stdout.write(render_report(sessions, skipped))
    return 0


if __name__ == "__main__":
    sys.exit(main())
