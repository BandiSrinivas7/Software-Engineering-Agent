"""Benchmark harness: measure how often the agent *actually* resolves tasks.

Each task directory contains:
    repo/         a small buggy project with visible tests
    issue.md      first line = title, rest = body (what the agent sees)
    hidden/       held-out tests the agent never sees (guards against overfitting to visible tests)
    oracle.json   a known-good patch, used to validate the task and to run offline

A task is RESOLVED only if the orchestrator verified the run AND the hidden tests pass.
Metrics: resolve rate (pass@1), mean steps, mean tokens, mean wall time.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .llm import LLM
from .sandbox import Workspace
from .scripted import oracle_llm
from .workflow import SolveOptions, solve


@dataclass
class TaskResult:
    task: str
    resolved: bool
    verified: bool
    hidden_pass: bool
    steps: int
    tokens: int
    seconds: float
    stop_reason: str


def load_issue(task_dir: Path) -> tuple[str, str]:
    lines = (task_dir / "issue.md").read_text().strip().splitlines()
    return lines[0].lstrip("# ").strip(), "\n".join(lines[1:]).strip()


def hidden_tests_pass(workspace: Path, hidden: Path, test_command: str = "python -m pytest -q") -> bool:
    """Copy held-out tests over the workspace (same relative paths as in the real repo)."""
    for src in hidden.rglob("*"):
        if src.is_file():
            dest = workspace / src.relative_to(hidden)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
    files = " ".join(str(f.relative_to(hidden)) for f in sorted(hidden.rglob("*.py"))
                     if f.name.startswith("test_") or f.name.endswith("_test.py"))
    return Workspace(workspace).run_trusted(f"{test_command} {files}", timeout=180).ok


def baseline_hidden_fails(task_dir: Path) -> bool:
    """Sanity check: the unmodified repo must FAIL the hidden tests."""
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp) / "repo"
        shutil.copytree(task_dir / "repo", dest)
        return not hidden_tests_pass(dest, task_dir / "hidden")


def run_eval(
    tasks_dir: Path,
    llm_factory: Callable[[Path], LLM],
    out_dir: Path,
    max_steps: int = 30,
    limit: int | None = None,
    verbose: bool = False,
    only_with_oracle: bool = False,
) -> list[TaskResult]:
    results: list[TaskResult] = []
    task_dirs = sorted(p for p in Path(tasks_dir).iterdir() if (p / "issue.md").exists()
                       and (not only_with_oracle or (p / "oracle.json").exists()))
    for task_dir in task_dirs[:limit]:
        title, body = load_issue(task_dir)
        report = solve(
            SolveOptions(repo=task_dir / "repo", issue_title=title, issue_body=body,
                         out_dir=out_dir / "runs", max_steps=max_steps, verbose=verbose),
            llm_factory(task_dir),
        )
        hidden = hidden_tests_pass(report.workspace, task_dir / "hidden")
        results.append(TaskResult(
            task=task_dir.name, resolved=report.verified and hidden, verified=report.verified,
            hidden_pass=hidden, steps=report.agent.steps, tokens=report.agent.usage.total,
            seconds=round(report.duration_s, 1), stop_reason=report.agent.stop_reason,
        ))
    return results


def oracle_factory(task_dir: Path) -> LLM:
    return oracle_llm(task_dir / "oracle.json")


def summarize(results: list[TaskResult]) -> str:
    n = len(results) or 1
    rows = ["| task | resolved | verified | hidden | steps | tokens | s |", "|---|---|---|---|---|---|---|"]
    for r in results:
        rows.append(
            f"| {r.task} | {'✅' if r.resolved else '❌'} | {r.verified} | {r.hidden_pass} "
            f"| {r.steps} | {r.tokens:,} | {r.seconds} |"
        )
    resolved = sum(r.resolved for r in results)
    rows.append("")
    rows.append(
        f"**Resolve rate: {resolved}/{len(results)} ({100 * resolved / n:.0f}%)** · "
        f"mean steps {sum(r.steps for r in results) / n:.1f} · "
        f"mean tokens {sum(r.tokens for r in results) // n:,}"
    )
    return "\n".join(rows)


def save(results: list[TaskResult], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(json.dumps([r.__dict__ for r in results], indent=2))
    (out_dir / "results.md").write_text(summarize(results) + "\n")
