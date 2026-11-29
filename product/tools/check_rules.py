#!/usr/bin/env python3
"""House rules, enforced mechanically instead of by review comments.

Every message is written for the agent that will read it: what is wrong, which rule it
breaks, and how to fix it. When a review keeps repeating the same comment, the comment
belongs here.
"""
from __future__ import annotations

import ast
import io
import re
import sys
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "meetstats"
TESTS = ROOT / "tests"
PACKAGE = "meetstats"

IO_ALLOWED = {"__main__.py"}
NO_TESTS_NEEDED = {"__init__.py"}
TEST_FILE_FOR = {"__main__.py": "test_cli.py"}


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def r1_stdlib_only(path: Path, tree: ast.AST) -> list[str]:
    allowed = set(sys.stdlib_module_names) | {PACKAGE, "__future__"}
    errors = []
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module]
        for name in names:
            top = name.split(".")[0]
            if top not in allowed:
                errors.append(
                    f"R1 {rel(path)}:{node.lineno} imports '{top}', which is not in the standard "
                    "library. This project is stdlib-only (AGENTS.md, 'Conventions'). Re-implement "
                    "it with the standard library, or write the need to BLOCKED.md for a human."
                )
    return errors


def r2_no_io_in_library(path: Path, tree: ast.AST) -> list[str]:
    if path.name in IO_ALLOWED:
        return []
    errors = []
    for node in ast.walk(tree):
        bad = None
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"print", "input"}:
            bad = f"{node.func.id}()"
        elif (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
              and node.value.id == "sys" and node.attr in {"stdout", "stderr", "stdin", "exit"}):
            bad = f"sys.{node.attr}"
        if bad:
            errors.append(
                f"R2 {rel(path)}:{node.lineno} uses {bad}. Library modules are pure: return data or "
                "strings and let src/meetstats/__main__.py do all I/O (AGENTS.md, 'Conventions')."
            )
    return errors


def r3_module_has_tests(path: Path) -> list[str]:
    if path.name in NO_TESTS_NEEDED:
        return []
    expected = TESTS / TEST_FILE_FOR.get(path.name, f"test_{path.stem}.py")
    if expected.exists():
        return []
    return [
        f"R3 {rel(path)} has no {rel(expected)}. Every module needs its own test file, written "
        "from the spec (AGENTS.md, 'Conventions')."
    ]


def r4_tests_follow_3a(path: Path, tree: ast.AST) -> list[str]:
    source = path.read_text(encoding="utf-8")
    comments: dict[int, str] = {}
    for tok in tokenize.generate_tokens(io.StringIO(source).readline):
        if tok.type == tokenize.COMMENT:
            comments[tok.start[0]] = tok.string.upper()
    errors = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            text = " ".join(c for line, c in comments.items() if node.lineno <= line <= node.end_lineno)
            missing = [m for m in ("ACT", "ASSERT") if not re.search(rf"\b{m}\b", text)]
            if missing:
                errors.append(
                    f"R4 {rel(path)}::{node.name} is missing the {' and '.join('# ' + m for m in missing)} "
                    "marker(s). Tests follow the 3A convention (AGENTS.md, 'Conventions')."
                )
    return errors


def main() -> int:
    errors: list[str] = []
    for path in sorted(SRC.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        errors += r1_stdlib_only(path, tree)
        errors += r2_no_io_in_library(path, tree)
        errors += r3_module_has_tests(path)
    for path in sorted(TESTS.glob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        errors += r4_tests_follow_3a(path, tree)

    for error in errors:
        print(error)
    print(f"house rules: {len(errors)} violation(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
