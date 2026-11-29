"""How the factory talks to a coding agent.

The factory does not care which agent does the work. It hands over a role, a prompt and a
folder, waits, and then checks the result itself. Swap the agent, keep the factory.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass
class AgentResult:
    ok: bool
    cost_usd: float = 0.0
    seconds: float = 0.0


# What each role is allowed to do. The worker can edit and run Python, nothing else:
# no git, no network tools. The evaluator can read, diff and write its review.
TOOLS = {
    "planner": "Read,Glob,Grep,Write,Edit",
    "worker": "Read,Glob,Grep,Write,Edit,Bash(python *),Bash(python3 *),Bash(pytest *)",
    "evaluator": "Read,Glob,Grep,Write,Bash(git diff *),Bash(git log *),Bash(python tools/verify.py)",
}
MAX_TURNS = {"planner": 30, "worker": 60, "evaluator": 30}


class ClaudeCode:
    """Claude Code in headless mode (`claude -p`): one fresh context per call."""

    name = "claude"

    def __init__(self) -> None:
        self.bin = shutil.which("claude")
        if not self.bin:
            raise SystemExit("`claude` is not on PATH. Install Claude Code or use --agent replay.")

    def run(self, role: str, prompt: str, cwd: Path, log_path: Path, **_) -> AgentResult:
        cmd = [
            self.bin, "-p",
            "--output-format", "json",
            "--permission-mode", "acceptEdits",
            "--allowedTools", TOOLS[role],
            "--max-turns", str(MAX_TURNS[role]),
        ]
        if os.environ.get("FACTORY_MODEL"):
            cmd += ["--model", os.environ["FACTORY_MODEL"]]
        started = time.monotonic()
        # The prompt goes through stdin: no quoting problems, no command-line length limits.
        proc = subprocess.run(cmd, input=prompt, cwd=cwd, capture_output=True, encoding="utf-8",
                              errors="replace", timeout=3600)
        log_path.write_text(proc.stdout + "\n--- stderr ---\n" + proc.stderr, encoding="utf-8")
        cost = 0.0
        try:
            cost = float(json.loads(proc.stdout).get("total_cost_usd") or 0.0)
        except (ValueError, AttributeError):
            pass
        return AgentResult(proc.returncode == 0, cost, time.monotonic() - started)


class Codex:
    """OpenAI Codex CLI in non-interactive mode. Check the flags against your Codex version."""

    name = "codex"

    def __init__(self) -> None:
        self.bin = shutil.which("codex")
        if not self.bin:
            raise SystemExit("`codex` is not on PATH. Install the Codex CLI or use --agent replay.")

    def run(self, role: str, prompt: str, cwd: Path, log_path: Path, **_) -> AgentResult:
        started = time.monotonic()
        proc = subprocess.run([self.bin, "exec", "--full-auto", prompt], cwd=cwd, capture_output=True,
                              encoding="utf-8", errors="replace", timeout=3600)
        log_path.write_text(proc.stdout + "\n--- stderr ---\n" + proc.stderr, encoding="utf-8")
        return AgentResult(proc.returncode == 0, 0.0, time.monotonic() - started)


class Replay:
    """A scripted run, replayed. Not an agent: a stand-in for rehearsing the demo.

    It writes prepared files (factory/replay/) with a short delay so you can see the
    parallelism. It makes the same two mistakes every time, so the demo always shows a failing
    verify and a failing holdout scenario being caught.
    """

    name = "replay"

    def __init__(self, root: Path) -> None:
        self.root = root
        self.delay = float(os.environ.get("FACTORY_REPLAY_DELAY", "2.0"))

    def _sleep(self, key: str) -> None:
        time.sleep(self.delay * (1 + (sum(map(ord, key)) % 5) / 4))

    def run(self, role: str, prompt: str, cwd: Path, log_path: Path, *, task_id: str = "",
            attempt: int = 1, round_no: int = 1, spec_dir: str = "") -> AgentResult:
        started = time.monotonic()
        self._sleep(f"{role}{task_id}{attempt}")
        if role == "planner":
            shutil.copytree(self.root / "plan", cwd / spec_dir, dirs_exist_ok=True)
        elif role == "worker":
            recorded = sorted(p for p in (self.root / "tasks" / task_id).glob("attempt*")
                              if int(p.name.removeprefix("attempt")) <= attempt)
            if recorded:
                shutil.copytree(recorded[-1], cwd, dirs_exist_ok=True)
        elif role == "evaluator":
            reviews = sorted(p for p in (self.root / "evaluator").glob("round*.json")
                             if int(p.stem.removeprefix("round")) <= round_no)
            shutil.copy(reviews[-1], cwd / "REVIEW.json")
        log_path.write_text(f"[replay] role={role} task={task_id} attempt={attempt}\n\n{prompt}",
                            encoding="utf-8")
        return AgentResult(True, 0.0, time.monotonic() - started)


def make_agent(name: str, factory_dir: Path):
    if name == "claude":
        return ClaudeCode()
    if name == "codex":
        return Codex()
    if name == "replay":
        return Replay(factory_dir / "replay")
    raise SystemExit(f"Unknown agent '{name}'. Use claude, codex or replay.")
