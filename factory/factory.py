#!/usr/bin/env python3
"""A deliberately small software factory.

    Humans own   : the spec, the harness (AGENTS.md, tools/), the holdout scenarios.
    Agents own   : the plan draft and the code.
    The factory  : scheduling, isolation, verification, merging and the evidence.

    python factory/factory.py init
    python factory/factory.py plan  001-room-usage-report     -> Gate 1: a human approves the plan
    python factory/factory.py build 001-room-usage-report     -> Gate 2: a human reviews the outcome
    python factory/factory.py run   001-room-usage-report --yes   (plan + build, unattended)
    python factory/factory.py status | reset

Standard library only. Read it top to bottom: it is the whole method.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agents import make_agent  # noqa: E402

FACTORY_DIR = Path(__file__).resolve().parent
ROOT = FACTORY_DIR.parent
PRODUCT = ROOT / "product"
HOLDOUT = ROOT / "holdout" / "scenarios"
WORK = ROOT / ".factory"

MAX_ATTEMPTS = int(os.environ.get("FACTORY_MAX_ATTEMPTS", "4"))  # per task (Ralph-style retries)
MAX_ROUNDS = int(os.environ.get("FACTORY_MAX_ROUNDS", "3"))      # evaluate -> fix -> evaluate
PARALLEL = int(os.environ.get("FACTORY_PARALLEL", "4"))
PROTECTED = ["specs/*", "tools/*", "AGENTS.md", "CLAUDE.md", "pyproject.toml", ".gitignore"]

REPO_LOCK = threading.Lock()   # worktree add/remove and merges touch shared git metadata
PRINT_LOCK = threading.Lock()
T0 = time.monotonic()


class FactoryError(Exception):
    pass


# ── small helpers ────────────────────────────────────────────────────────────────────────────

def say(who: str, msg: str) -> None:
    with PRINT_LOCK:
        print(f"[{time.monotonic() - T0:6.1f}s] {who:<9} {msg}", flush=True)


def git(*args: str, cwd: Path = PRODUCT, check: bool = True) -> str:
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, encoding="utf-8", errors="replace")
    if check and proc.returncode != 0:
        raise FactoryError(f"git {' '.join(args)} failed:\n{proc.stderr.strip()}")
    return proc.stdout.strip()


def render(template: str, **values: str) -> str:
    text = (FACTORY_DIR / "prompts" / template).read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def run_dir(spec: str) -> Path:
    path = WORK / "runs" / spec
    path.mkdir(parents=True, exist_ok=True)
    return path


def load_state(spec: str) -> dict:
    path = run_dir(spec) / "state.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"tasks": {}, "cost_usd": 0.0}


def save_state(spec: str, state: dict) -> None:
    (run_dir(spec) / "state.json").write_text(json.dumps(state, indent=2), encoding="utf-8")


def tail(text: str, lines: int = 80) -> str:
    return "\n".join(text.strip().splitlines()[-lines:])


# ── isolation: one git worktree per unit of work ─────────────────────────────────────────────

def integration_worktree(spec: str) -> tuple[Path, str]:
    """The branch where finished tasks are merged. Humans review this branch at Gate 2."""
    path, branch = WORK / "worktrees" / spec, f"factory/{spec}"
    with REPO_LOCK:
        if not path.exists():
            if git("branch", "--list", branch):
                git("worktree", "add", str(path), branch)
            else:
                git("worktree", "add", "-b", branch, str(path), "main")
    return path, branch


def remove_worktree(path: Path, branch: str) -> None:
    with REPO_LOCK:
        if path.exists():
            git("worktree", "remove", "--force", str(path), check=False)
        git("worktree", "prune", check=False)
        git("branch", "-D", branch, check=False)


# ── verification: the factory never takes the agent's word for it ────────────────────────────

def run_verify(cwd: Path) -> tuple[bool, str]:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
    proc = subprocess.run([sys.executable, "tools/verify.py"], cwd=cwd, env=env, capture_output=True,
                          encoding="utf-8", errors="replace", timeout=900)
    return proc.returncode == 0, proc.stdout + proc.stderr


def run_holdout(code_dir: Path) -> list[dict]:
    """Run the human-written end-to-end scenarios that no agent can see."""
    results = []
    env = {**os.environ, "PYTHONPATH": str(code_dir / "src"), "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONIOENCODING": "utf-8"}
    for scenario in sorted(p for p in HOLDOUT.iterdir() if p.is_dir()):
        args = (scenario / "args").read_text(encoding="utf-8").split()
        proc = subprocess.run([sys.executable, "-m", "meetstats", *args], cwd=scenario, env=env,
                              capture_output=True, encoding="utf-8", errors="replace", timeout=60)
        want_out = (scenario / "expected_stdout").read_text(encoding="utf-8")
        want_exit = int((scenario / "expected_exit").read_text(encoding="utf-8")) if (scenario / "expected_exit").exists() else 0
        problems = []
        if proc.returncode != want_exit:
            problems.append(f"exit code {proc.returncode}, expected {want_exit}")
        if proc.stdout.replace("\r\n", "\n") != want_out:
            problems.append(f"stdout differs.\n--- expected\n{want_out}--- got\n{proc.stdout}")
        if (scenario / "expected_stderr").exists():
            want_err = (scenario / "expected_stderr").read_text(encoding="utf-8").strip()
            if proc.stderr.strip() != want_err:
                problems.append(f"stderr: expected {want_err!r}, got {proc.stderr.strip()!r}")
        results.append({"name": scenario.name, "ok": not problems,
                        "story": (scenario / "story.md").read_text(encoding="utf-8").strip(),
                        "detail": "\n".join(problems)})  # detail is for humans only
    return results


# ── the plan: decomposition into tasks that can run in parallel ──────────────────────────────

def load_tasks(spec_dir: Path) -> list[dict]:
    return json.loads((spec_dir / "tasks.json").read_text(encoding="utf-8"))["tasks"]


def waves(tasks: list[dict]) -> list[list[dict]]:
    """Group tasks into waves: every task in a wave only depends on earlier waves."""
    done: set[str] = set()
    remaining = list(tasks)
    result = []
    while remaining:
        ready = [t for t in remaining if set(t["depends_on"]) <= done]
        if not ready:
            raise FactoryError("tasks.json has a dependency cycle")
        result.append(ready)
        done |= {t["id"] for t in ready}
        remaining = [t for t in remaining if t["id"] not in done]
    return result


def validate_plan(spec_dir: Path) -> list[str]:
    if not (spec_dir / "plan.md").exists():
        return ["plan.md is missing"]
    try:
        tasks = load_tasks(spec_dir)
    except (FileNotFoundError, ValueError, KeyError) as exc:
        return [f"tasks.json is missing or malformed: {exc}"]
    errors, ids, owners = [], {t.get("id") for t in tasks}, {}
    for t in tasks:
        missing = {"id", "title", "goal", "acceptance", "owns", "depends_on"} - set(t)
        if missing:
            errors.append(f"{t.get('id')}: missing keys {sorted(missing)}")
            continue
        errors += [f"{t['id']}: depends on unknown task {d}" for d in t["depends_on"] if d not in ids]
        for path in t["owns"]:
            if not path.startswith(("src/", "tests/")) or any(fnmatch.fnmatch(path, p) for p in PROTECTED):
                errors.append(f"{t['id']}: may not own {path}")
            if path in owners:
                errors.append(f"{path} is owned by both {owners[path]} and {t['id']}")
            owners[path] = t["id"]
    if not errors:
        try:
            waves(tasks)
        except FactoryError as exc:
            errors.append(str(exc))
    return errors


def print_plan(spec_dir: Path) -> None:
    for n, wave in enumerate(waves(load_tasks(spec_dir)), 1):
        print(f"  wave {n}  " + "   ".join(f"{t['id']}: {t['title']}" for t in wave))


# ── one task: fresh agent context per attempt, mechanical feedback between attempts ──────────

def scope_violations(changed: list[str], owns: list[str]) -> list[str]:
    def allowed(path: str) -> bool:
        return any(fnmatch.fnmatch(path, pattern) for pattern in owns) and \
            not any(fnmatch.fnmatch(path, p) for p in PROTECTED)
    return [p for p in changed if not allowed(p)]


def revert(path: str, cwd: Path) -> None:
    tracked = subprocess.run(["git", "cat-file", "-e", f"HEAD:{path}"], cwd=cwd,
                             capture_output=True).returncode == 0
    if tracked:
        git("checkout", "HEAD", "--", path, cwd=cwd)
    else:
        git("rm", "-q", "--cached", "-f", path, cwd=cwd, check=False)
        (cwd / path).unlink(missing_ok=True)


def run_task(agent, spec: str, task: dict, integration: Path) -> dict:
    tid, logs = task["id"], run_dir(spec)
    path, branch = WORK / "worktrees" / f"{spec}--{tid}", f"factory/{spec}--{tid}"
    remove_worktree(path, branch)  # leftovers from an interrupted run
    with REPO_LOCK:
        base = git("rev-parse", "HEAD", cwd=integration)
        git("worktree", "add", "-q", "-b", branch, str(path), base)

    feedback, cost = task.get("feedback", ""), 0.0
    for attempt in range(1, MAX_ATTEMPTS + 1):
        say(tid, f"attempt {attempt}: agent working (fresh context)...")
        brief = {k: v for k, v in task.items() if k != "feedback"}
        prompt = render("worker.md", SPEC=spec, TASK_JSON=json.dumps(brief, indent=2),
                        FEEDBACK=f"\n## Feedback from the factory\n\n{feedback}\n" if feedback else "")
        result = agent.run("worker", prompt, path, logs / f"{tid}-attempt{attempt}.log",
                           task_id=tid, attempt=attempt)
        cost += result.cost_usd

        if (path / "BLOCKED.md").exists():
            question = (path / "BLOCKED.md").read_text(encoding="utf-8").strip()
            say(tid, "BLOCKED: the agent needs a human decision.")
            return {"id": tid, "status": "blocked", "attempts": attempt, "cost_usd": cost, "question": question}

        git("add", "-A", cwd=path)
        changed = git("diff", "--cached", "--name-only", "HEAD", cwd=path).splitlines()
        outside = scope_violations(changed, task["owns"])
        if outside:
            for p in outside:
                revert(p, path)
            feedback = ("Your previous attempt changed files you do not own, and those changes were "
                        f"reverted: {', '.join(outside)}. Only touch: {', '.join(task['owns'])}.")
            say(tid, f"touched files it does not own ({', '.join(outside)}): reverted.")
            continue
        if not changed:
            feedback = "Your previous attempt changed nothing. The task is not done."
            say(tid, "no changes.")
            continue

        ok, output = run_verify(path)
        (logs / f"{tid}-attempt{attempt}.verify.txt").write_text(output, encoding="utf-8")
        if ok:
            git("add", "-A", cwd=path)
            git("commit", "-q", "-m", f"{tid}: {task['title']}", "-m", f"Factory-Attempts: {attempt}", cwd=path)
            with REPO_LOCK:
                merged = subprocess.run(["git", "merge", "--no-ff", "-q", "-m", f"merge {tid}: {task['title']}",
                                         branch], cwd=integration, capture_output=True, encoding="utf-8", errors="replace")
                if merged.returncode != 0:
                    git("merge", "--abort", cwd=integration, check=False)
            if merged.returncode != 0:
                say(tid, "merge conflict: the plan let two tasks overlap. Escalating.")
                return {"id": tid, "status": "failed", "attempts": attempt, "cost_usd": cost,
                        "question": merged.stdout + merged.stderr}
            remove_worktree(path, branch)
            say(tid, f"verify PASSED by the factory -> merged (attempt {attempt}).")
            return {"id": tid, "status": "done", "attempts": attempt, "cost_usd": cost}

        failing = [line for line in output.splitlines() if "FAILED" in line or line.startswith("R")][:3]
        say(tid, "verify FAILED -> feeding the failure back. " + (" | ".join(failing))[:120])
        feedback = ("The factory ran `python tools/verify.py` after your previous attempt and it FAILED. "
                    "Fix the cause, not the symptom. Do not weaken or delete tests.\n\n"
                    f"```\n{tail(output)}\n```")

    say(tid, f"gave up after {MAX_ATTEMPTS} attempts. Escalating to a human.")
    return {"id": tid, "status": "failed", "attempts": MAX_ATTEMPTS, "cost_usd": cost,
            "question": f"See {logs.relative_to(ROOT)}/{tid}-attempt*.verify.txt"}


# ── evaluation: an independent judge plus scenarios nobody could optimise for ────────────────

def evaluate(agent, spec: str, integration: Path, round_no: int) -> dict:
    say("evaluate", f"round {round_no}: verify on the integration branch...")
    verify_ok, verify_out = run_verify(integration)
    say("evaluate", f"verify {'PASS' if verify_ok else 'FAIL'}. Running holdout scenarios...")
    holdout = run_holdout(integration)
    for h in holdout:
        say("holdout", f"{'ok  ' if h['ok'] else 'FAIL'} {h['name']}")

    say("evaluate", "independent evaluator agent reviewing the diff against the spec...")
    result = agent.run("evaluator", render("evaluator.md", SPEC=spec), integration,
                       run_dir(spec) / f"evaluator-round{round_no}.log", round_no=round_no)
    review_file = integration / "REVIEW.json"
    try:
        review = json.loads(review_file.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        review = {"verdict": "FAIL", "findings": [{"severity": "blocker", "issue": "The evaluator wrote no valid REVIEW.json."}]}
    review_file.unlink(missing_ok=True)
    git("checkout", "--", ".", cwd=integration, check=False)  # the evaluator must not change code
    git("clean", "-fdq", cwd=integration, check=False)
    say("evaluate", f"evaluator verdict: {review.get('verdict')}")

    ok = verify_ok and all(h["ok"] for h in holdout) and review.get("verdict") == "PASS"
    report = {"round": round_no, "ok": ok, "verify_ok": verify_ok, "verify_tail": tail(verify_out, 40),
              "holdout": holdout, "review": review, "cost_usd": result.cost_usd}
    (run_dir(spec) / f"evaluation-round{round_no}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def fix_task(spec_dir: Path, round_no: int, report: dict) -> dict:
    """Turn evaluation results into one more task. Holdout failures are given as stories only."""
    lines = []
    if not report["verify_ok"]:
        lines += ["verify fails on the integration branch:", "```", report["verify_tail"], "```"]
    failed = [h for h in report["holdout"] if not h["ok"]]
    if failed:
        lines.append("These user stories fail in acceptance testing (expected outputs are not shared):")
        lines += [f"- {h['story']}" for h in failed]
    findings = [f for f in report["review"].get("findings", []) if f.get("severity") in ("blocker", "major")]
    if findings:
        lines.append("The independent evaluator reported:")
        lines += [f"- [{f.get('severity')}] {f.get('criterion', '')} {f.get('file', '')}: "
                  f"{f.get('issue', '')} Suggestion: {f.get('suggestion', '')}" for f in findings]
    all_ac = sorted({ac for t in load_tasks(spec_dir) for ac in t["acceptance"]})
    return {"id": f"FIX{round_no}", "title": "Fix what evaluation found", "acceptance": all_ac,
            "goal": "Make the failing stories and findings below pass, with a test that would have caught each one.",
            "owns": ["src/meetstats/*.py", "tests/*.py"], "depends_on": [], "feedback": "\n".join(lines)}


# ── delivery: a branch and the evidence, ready for the human at Gate 2 ───────────────────────

def deliver(spec: str, branch: str, state: dict, reports: list[dict]) -> None:
    last = reports[-1]
    rows = "\n".join(f"| {tid} | {t['status']} | {t['attempts']} | ${t['cost_usd']:.2f} |"
                     for tid, t in state["tasks"].items())
    holdout = "\n".join(f"- {'PASS' if h['ok'] else 'FAIL'} `{h['name']}`: {h['story']}" for h in last["holdout"])
    findings = "\n".join(f"- [{f.get('severity')}] {f.get('issue')}" for f in last["review"].get("findings", [])) or "- none"
    summary = f"""# {spec}: built by the factory

Spec: `specs/{spec}/spec.md`, plan: `specs/{spec}/plan.md`. Branch: `{branch}`.

## Tasks
| Task | Status | Attempts | Agent cost |
| --- | --- | --- | --- |
{rows}

## Evaluation (round {last['round']} of {len(reports)})
- verify: {'PASS' if last['verify_ok'] else 'FAIL'}
- independent evaluator: {last['review'].get('verdict')}

Holdout scenarios:
{holdout}

Evaluator notes:
{findings}

Total agent cost: ${state['cost_usd']:.2f}

## Gate 2: what the human reviewer decides
1. Does this do what we meant? Read the spec, then try it. Do not start with the diff.
2. Was anything learned that belongs in the harness (AGENTS.md, a house rule, a scenario)?
3. Is the spec still right, now that it exists?
"""
    path = run_dir(spec) / "summary.md"
    path.write_text(summary, encoding="utf-8")
    say("deliver", f"evidence written to {path.relative_to(ROOT)}")
    if os.environ.get("FACTORY_DELIVER") == "gh" and shutil.which("gh") and git("remote", check=False):
        git("push", "-u", "origin", branch)
        subprocess.run(["gh", "pr", "create", "--draft", "--base", "main", "--head", branch,
                        "--title", f"{spec} (factory)", "--body-file", str(path)], cwd=PRODUCT, check=True)
        say("deliver", "draft PR opened. Gate 2 is yours.")
    else:
        say("deliver", f"Gate 2 is yours:  cd product && git diff main...{branch}")


# ── commands ─────────────────────────────────────────────────────────────────────────────────

def cmd_init(_args) -> int:
    if (PRODUCT / ".git").exists():
        print("product/ is already a git repository.")
        return 0
    git("init", "-q", "-b", "main")
    if not git("config", "user.name", check=False):
        git("config", "user.name", "Factory Demo")
        git("config", "user.email", "factory@example.invalid")
    git("config", "gc.auto", "0")
    git("add", "-A")
    git("commit", "-q", "-m", "Human-owned starting point: spec and harness, no product code")
    print("product/ initialised on branch main.")
    return 0


def cmd_plan(args) -> int:
    agent = make_agent(args.agent, FACTORY_DIR)
    integration, branch = integration_worktree(args.spec)
    spec_dir = integration / "specs" / args.spec
    if not (spec_dir / "spec.md").exists():
        raise FactoryError(f"No spec at product/specs/{args.spec}/spec.md")
    if (spec_dir / "tasks.json").exists():
        print(f"A plan already exists on {branch}:")
        print_plan(spec_dir)
        return 0

    feedback = ""
    for attempt in range(1, 4):
        say("planner", f"attempt {attempt}: reading AGENTS.md and the spec, drafting plan.md + tasks.json...")
        state = load_state(args.spec)
        result = agent.run("planner", render("planner.md", SPEC=args.spec, SPEC_DIR=f"specs/{args.spec}",
                                             FEEDBACK=feedback), integration,
                           run_dir(args.spec) / f"planner-attempt{attempt}.log", spec_dir=f"specs/{args.spec}")
        state["cost_usd"] += result.cost_usd
        save_state(args.spec, state)
        if (integration / "BLOCKED.md").exists():
            print("\nThe planner needs a human decision:\n")
            print((integration / "BLOCKED.md").read_text(encoding="utf-8"))
            return 3
        errors = validate_plan(spec_dir)
        if not errors:
            break
        say("planner", f"plan rejected by the factory: {errors[0]}")
        feedback = "\nYour previous plan was rejected:\n" + "\n".join(f"- {e}" for e in errors)
    else:
        raise FactoryError("The planner could not produce a valid plan. A human should plan this one.")

    git("add", f"specs/{args.spec}", cwd=integration)
    git("commit", "-q", "-m", f"plan({args.spec}): planner draft", cwd=integration)
    git("checkout", "--", ".", cwd=integration, check=False)  # the planner only writes the plan
    git("clean", "-fdq", cwd=integration, check=False)
    print(f"\nPlan committed on {branch}:")
    print_plan(spec_dir)
    print(f"\nGATE 1. Read .factory/worktrees/{args.spec}/specs/{args.spec}/plan.md and tasks.json.")
    print("Edit and commit if needed. When you are happy:  python factory/factory.py build", args.spec)
    return 0


def cmd_build(args) -> int:
    agent = make_agent(args.agent, FACTORY_DIR)
    integration, branch = integration_worktree(args.spec)
    spec_dir = integration / "specs" / args.spec
    if validate_plan(spec_dir):
        raise FactoryError("No approved plan. Run `plan` first.")
    state = load_state(args.spec)

    for n, wave in enumerate(waves(load_tasks(spec_dir)), 1):
        todo = [t for t in wave if state["tasks"].get(t["id"], {}).get("status") != "done"]
        if not todo:
            continue
        say("factory", f"wave {n}: {', '.join(t['id'] for t in todo)}"
            + (" in parallel, one worktree each" if len(todo) > 1 else ", in its own worktree"))
        with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
            results = list(pool.map(lambda t: run_task(agent, args.spec, t, integration), todo))
        for r in results:
            state["tasks"][r["id"]] = r
            state["cost_usd"] += r["cost_usd"]
        save_state(args.spec, state)
        stuck = [r for r in results if r["status"] != "done"]
        if stuck:
            for r in stuck:
                print(f"\n{r['id']} is {r['status']}. A human is needed:\n{r.get('question', '')}")
            return 3

    reports = []
    for round_no in range(1, MAX_ROUNDS + 1):
        report = evaluate(agent, args.spec, integration, round_no)
        reports.append(report)
        state["cost_usd"] += report["cost_usd"]
        if report["ok"]:
            save_state(args.spec, state)
            deliver(args.spec, branch, state, reports)
            return 0
        if round_no == MAX_ROUNDS:
            break
        task = fix_task(spec_dir, round_no, report)
        say("factory", f"evaluation failed -> new task {task['id']} with the findings as its brief")
        result = run_task(agent, args.spec, task, integration)
        state["tasks"][task["id"]] = result
        state["cost_usd"] += result["cost_usd"]
        save_state(args.spec, state)
        if result["status"] != "done":
            print(f"\n{task['id']} is {result['status']}. A human is needed:\n{result.get('question', '')}")
            return 3

    save_state(args.spec, state)
    print(f"\nStill failing after {MAX_ROUNDS} rounds. Read .factory/runs/{args.spec}/evaluation-round*.json:")
    print("the fix is usually in the spec or the harness, not in the code.")
    return 3


def cmd_run(args) -> int:
    code = cmd_plan(args)
    if code != 0:
        return code
    if not args.yes:
        if not sys.stdin.isatty() or input("\nApprove the plan and build? [y/N] ").strip().lower() != "y":
            print("Stopped at Gate 1.")
            return 0
    return cmd_build(args)


def cmd_status(_args) -> int:
    for state_file in sorted((WORK / "runs").glob("*/state.json")):
        state = json.loads(state_file.read_text(encoding="utf-8"))
        print(f"{state_file.parent.name}   agent cost ${state['cost_usd']:.2f}")
        for tid, t in state["tasks"].items():
            print(f"  {tid:<5} {t['status']:<8} attempts={t['attempts']}")
    if not (WORK / "runs").exists():
        print("Nothing has run yet.")
    return 0


def cmd_reset(_args) -> int:
    """Back to the human-owned starting point, to rehearse the demo again."""
    if (PRODUCT / ".git").exists():
        for line in git("worktree", "list", "--porcelain").splitlines():
            if line.startswith("worktree ") and Path(line[9:]).resolve() != PRODUCT.resolve():
                git("worktree", "remove", "--force", line[9:], check=False)
        git("worktree", "prune", check=False)
        for b in git("branch", "--list", "factory/*", "--format=%(refname:short)").splitlines():
            git("branch", "-D", b, check=False)
    shutil.rmtree(WORK, ignore_errors=True)
    print("Reset: no worktrees, no factory branches, no run logs. main is untouched.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--agent", default=os.environ.get("FACTORY_AGENT", "replay"),
                        help="claude | codex | replay (default: replay, a scripted run that costs nothing)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init").set_defaults(func=cmd_init)
    for name, func in (("plan", cmd_plan), ("build", cmd_build), ("run", cmd_run)):
        p = sub.add_parser(name)
        p.add_argument("spec", help="folder name under product/specs/, e.g. 001-room-usage-report")
        if name == "run":
            p.add_argument("--yes", action="store_true", help="skip Gate 1 (unattended runs)")
        p.set_defaults(func=func)
    sub.add_parser("status").set_defaults(func=cmd_status)
    sub.add_parser("reset").set_defaults(func=cmd_reset)
    args = parser.parse_args()
    if args.command in ("plan", "build", "run"):
        say("factory", f"agent: {args.agent}" + ("  (scripted run, no tokens spent)" if args.agent == "replay" else ""))
    try:
        return args.func(args)
    except FactoryError as exc:
        print(f"\nfactory: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
