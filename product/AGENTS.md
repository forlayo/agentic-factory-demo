# AGENTS.md

A map, not a manual. Read this first; follow the links for detail.

## Project snapshot

`meetstats` turns a CSV export of meeting sessions into a short room usage report.
Python 3.10+, standard library only, tests with pytest.

## Security

- Never write credentials, API keys or connection strings into code, tests or prompts.
- Never log personal or sensitive data.
- Never add a dependency: flag the need in BLOCKED.md.
- Never read files outside this repository or paste secrets or raw production logs into a prompt.
- Flag any change that affects network exposure or access control.

## How work happens in this repository

Nobody types product code here. Humans write the **spec** and maintain the **harness**
(this file, `tools/`, and acceptance scenarios that live outside this repo). Agents write
the plan draft and the code. You are probably one of several agents working in parallel,
each in its own copy of the repository, each owning different files.

| What | Where | Who changes it |
| --- | --- | --- |
| What to build and why | `specs/<NNN-name>/spec.md` | Humans |
| How to build it | `specs/<NNN-name>/plan.md`, `tasks.json` | Planner agent, approved by a human |
| Definition of done | `tools/verify.py`, `tools/check_rules.py` | Humans |
| Product code | `src/meetstats/` | Worker agents |
| Tests | `tests/` | Worker agents |

## Definition of done

`python tools/verify.py` exits 0. Nothing else counts — not a summary, not "it should work".
It runs the house rules (`tools/check_rules.py`) and the whole test suite.

## Conventions

- Library modules under `src/meetstats/` are pure: they take data and return data.
  Only `src/meetstats/__main__.py` reads arguments and writes to stdout/stderr.
- Standard library only. A new dependency is a human decision, not yours.
- Every module `src/meetstats/<name>.py` has `tests/test_<name>.py`
  (`__main__.py` is tested in `tests/test_cli.py`).
- Tests follow the house standard: test the spec, not the implementation; one behaviour per
  test; the name says the behaviour (`test_skips_rows_where_end_is_before_start`); mark the
  sections with `# ARRANGE`, `# ACT`, `# ASSERT`; cover the boundaries; no mirror tests,
  no tautological asserts.

## Boundaries

- Touch only the files your task owns. Anything else is reverted and counts as a failed attempt.
- Never weaken, skip or delete a test to make verify pass. Fix the cause.
- If the spec is ambiguous, contradictory, or the task needs a file you do not own, write the
  question to `BLOCKED.md` at the repository root and stop. A human answers; you do not guess.
