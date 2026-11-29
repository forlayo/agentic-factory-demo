# Agentic factory demo

The smallest complete example we could build of how software gets made when agents write the
code: humans write **intent** and maintain the **harness**; agents plan and implement in
parallel; the system, not the agent, decides what is done; a human looks twice — at the plan and
at the outcome.

It builds a tiny tool (`meetstats`, a room usage report from a CSV of meeting sessions) so that
every part of the method fits on one screen.

## The method in one picture

```mermaid
flowchart LR
    H1([Human: spec.md + holdout stories]) --> P[Planner agent<br/>plan.md + tasks.json]
    P --> G1{{Gate 1<br/>human approves plan}}
    G1 --> W1[Worker T1]
    W1 --> W2[Worker T2] & W3[Worker T3]
    W2 & W3 --> W4[Worker T4]
    W1 & W2 & W3 & W4 -.->|"fresh context per attempt<br/>verify fails → feedback → retry"| V[(tools/verify.py)]
    W4 --> E[Evaluation<br/>verify + holdout + evaluator agent]
    E -- fails --> F[Fix task<br/>stories + findings as brief] --> E
    E -- passes --> G2{{Gate 2<br/>human reviews outcome}}
    G2 -.->|lessons| R[Harness: AGENTS.md,<br/>house rules, scenarios]
```

## Who owns what

| Layer | Folder | Owner | Agents can see it? |
| --- | --- | --- | --- |
| Intent | `product/specs/<NNN>/spec.md` | Human | Yes, it is their contract |
| Harness | `product/AGENTS.md`, `product/tools/` | Human | Yes, but cannot change it |
| Holdout | `holdout/scenarios/` | Human | **No**. Only the failing story's sentence |
| Plan | `product/specs/<NNN>/plan.md`, `tasks.json` | Planner agent, approved by a human | Yes |
| Code and tests | `product/src/`, `product/tests/` | Worker agents | Yes |
| Orchestration | `factory/` | Platform (humans, once) | No |
| Evidence | `.factory/runs/<NNN>/` | The factory | No |

## The seven rules it demonstrates

1. **Humans write intent, not code.** The spec says what and why, with testable acceptance
   criteria. The plan says how, and is drafted by an agent.
2. **Done is mechanical.** `python tools/verify.py` exits 0, run by the factory itself. An agent
   saying "done" means nothing.
3. **Fresh context per unit of work.** Every attempt is a new agent session. State lives in
   files and git, not in a chat window (this is the Ralph loop).
4. **Isolation enables parallelism.** One git worktree per task, one owner per file, so tasks
   in the same wave never collide. Files outside a task's ownership are reverted.
5. **The one who builds does not grade.** An independent evaluator agent reviews the diff
   against the spec, and holdout scenarios the builders never saw decide acceptance.
6. **Humans are exception handlers.** Two gates (plan, outcome) plus `BLOCKED.md` when an agent
   needs a decision. No watching agents type.
7. **Every failure is a harness bug.** If something slipped through, fix the spec, AGENTS.md,
   a house rule or a scenario, so it cannot slip through again.

## Run it (scripted agents, no tokens, ~20 s)

Needs Python 3.10+, git and pytest (`python -m pip install pytest`).

```bash
python factory/factory.py init                          # product/ becomes a git repo on main
python factory/factory.py plan  001-room-usage-report   # Gate 1: read plan.md and tasks.json
python factory/factory.py build 001-room-usage-report   # waves, retries, evaluation, evidence
cat .factory/runs/001-room-usage-report/summary.md      # Gate 2 starts here
python factory/factory.py reset                         # back to the start, to rehearse again
```

`--agent replay` (the default) replays a scripted run with two deliberate mistakes, so the demo is the
same every time: T3 breaks the tie rule and its own test catches it; T4 sorts rooms by name, its
own tests pass, and both the holdout scenario `02-ranking-rooms` and the evaluator catch it.
`FACTORY_REPLAY_DELAY=4` slows it down for recording.

## Run it for real

```bash
python factory/factory.py --agent claude run 001-room-usage-report      # asks at Gate 1
python factory/factory.py --agent claude run 001-room-usage-report --yes # unattended
```

Uses Claude Code headless (`claude -p`) with per-role tool allow-lists (see `factory/agents.py`).
`FACTORY_MODEL`, `FACTORY_PARALLEL`, `FACTORY_MAX_ATTEMPTS` and `FACTORY_MAX_ROUNDS` tune it.
Agent cost per task is in the summary. Workers can edit files and run Python without asking,
so run real sessions inside a container or VM, never on a machine with credentials you care
about. Write a new spec as `product/specs/002-.../spec.md` and run the same commands.

## Taking it to a real repository

The script is a teaching tool. In production, use the platform you already have — Claude Code
background agents and agent teams, the Copilot or Codex cloud agents started from an issue, or a
missions-style orchestrator — and keep the method:

| In this demo | In a product repo |
| --- | --- |
| `spec.md` with AC-n | The ticket, rewritten as a spec with acceptance criteria before it goes to an agent |
| `tools/verify.py` | One command: build + lint + unit tests (+ a hardware-in-the-loop smoke run if you ship devices) |
| `tools/check_rules.py` | The review comments you keep repeating, turned into checks with fix-it messages |
| `holdout/` | End-to-end scenarios outside the repo: e2e suites, staging journeys, hardware-in-the-loop runs |
| `AGENTS.md` | A ~100-line map with the canonical Security section, pointing to deeper docs |
| `summary.md` | The PR description: tasks, attempts, holdout results, evaluator findings, cost |

When **not** to fan out: deeply coupled work (a subtle bug that crosses the whole pipeline)
goes better with one agent working sequentially against a reference or a reproduction. Fan-out
pays when the work splits into pieces with clean boundaries.

## Honest limits of this demo

- The evaluator is the same kind of model as the workers; holdout scenarios and human Gate 2
  exist because of that.
- The scope check runs after the agent, not during. A sandbox with a read-only mount for
  `tools/` and `specs/` is the stronger version.
- The replay agent is canned. It shows the mechanics, not the intelligence.
