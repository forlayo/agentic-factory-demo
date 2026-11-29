# CLAUDE.md

@AGENTS.md

AGENTS.md is the source of truth, including the Security section. In short:

- DO read the task brief and `specs/<spec>/spec.md` before touching code.
- DO write tests from the spec first, then implement until `python tools/verify.py` exits 0.
- DO touch only the files your task owns.
- DON'T edit `specs/`, `tools/`, `AGENTS.md`, `CLAUDE.md` or `pyproject.toml`.
- DON'T commit, push or switch branches — the factory does that after re-verifying.
- DON'T guess when the spec is ambiguous: write the question to `BLOCKED.md` and stop.
