#!/usr/bin/env python3
"""The single definition of done for this repository.

Exit code 0 means the work is acceptable to the factory. Anything else means it is not.
Agents may run this as often as they like, but they cannot change it: tools/ is human-owned.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

STEPS = [
    ("house rules", [sys.executable, "tools/check_rules.py"]),
    ("tests", [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]),
]


def main() -> int:
    try:
        import pytest  # noqa: F401
    except ImportError:
        print("pytest is not installed. Install it with: python -m pip install pytest")
        print("VERIFY: FAIL (environment)")
        return 1

    for name, cmd in STEPS:
        print(f"== {name}: {' '.join(cmd[1:])}", flush=True)
        result = subprocess.run(cmd, cwd=ROOT)
        if result.returncode == 5 and name == "tests":
            print("No tests were collected. Every task must add tests "
                  "(AGENTS.md, 'Definition of done').")
        if result.returncode != 0:
            print(f"VERIFY: FAIL ({name})")
            return 1
    print("VERIFY: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
