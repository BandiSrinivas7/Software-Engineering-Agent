"""Orchestrator: the trustworthy shell around the untrusted agent loop.

    snapshot repo -> baseline tests -> agent loop -> INDEPENDENT verification -> (optional) PR

The agent never pushes. After it claims success, the orchestrator re-runs the tests itself and
applies policy checks (no empty patch, no tampering with existing tests, bounded diff size) and a
FAIL-TO-PASS check: there must be evidence the change fixes something. Either the baseline suite
was failing and now passes, or the agent added a test that fails on the original code and passes
on the fixed code. Only a verified patch can become a draft PR. This separation is the core
safety design.
"""

from __future__ import annotations

import json
import re
import shlex
import shutil
import tarfile
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path

from .agent import Agent, AgentResult
from .github import GitHubClient, pr_body
from .llm import LLM
from .prompts import build_task_prompt
from .report import render_markdown
from .sandbox import Workspace
from .tools import build_tools
from .trace import Tracer

GIT_ID = '-c user.name="sweagent" -c user.email="sweagent@users.noreply.github.com"'
TEST_FILE = re.compile(r"(^|/)(tests?/|test_[^/]*\.py$|[^/]*_test\.py$|conftest\.py$)")


@dataclass
class SolveOptions:
    repo: Path
    issue_title: str = ""
    issue_body: str = ""
    out_dir: Path = Path("sweagent-runs")
    test_command: str = "python -m pytest -x -q"
    max_steps: int = 30
    token_budget: int = 600_000
    allow_test_edits: bool = False
    require_fail_to_pass: bool = True
    max_diff_lines: int = 400
    open_pr: bool = False
    github_repo: str | None = None
    issue_number: int | None = None
    base_branch: str | None = None
    verbose: bool = False


@dataclass
class SolveReport:
    verified: bool
    agent: AgentResult
    baseline_ok: bool
    final_ok: bool
    patch: str
    files_changed: list[str]
    problems: list[str]
    run_dir: Path
    workspace: Path
    tool_counts: dict[str, int] = field(default_factory=dict)
    duration_s: float = 0.0
    pr_url: str | None = None
    branch: str = ""
    regression_evidence: str = ""

    def to_json(self) -> dict:
        return {
            "verified": self.verified, "baseline_ok": self.baseline_ok, "final_ok": self.final_ok,
            "stop_reason": self.agent.stop_reason, "steps": self.agent.steps,
            "tokens": self.agent.usage.total, "files_changed": self.files_changed,
            "problems": self.problems, "tool_counts": self.tool_counts,
            "duration_s": round(self.duration_s, 2), "pr_url": self.pr_url, "branch": self.branch,
            "regression_evidence": self.regression_evidence,
        }


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "task"


def _prepare_workspace(src: Path, dest: Path, branch: str) -> Workspace:
    shutil.copytree(
        src, dest,
        ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "sweagent-runs", ".venv"),
    )
    ws = Workspace(dest)
    if not (dest / ".git").exists():
        ws.run_trusted("git init -q")
    ws.run_trusted("git add -A")
    ws.run_trusted(f'git {GIT_ID} commit -q --allow-empty -m "sweagent: baseline snapshot"')
    ws.run_trusted(f"git checkout -q -b {branch}")
    return ws


def _policy_check(
    ws: Workspace, opts: SolveOptions, base_sha: str
) -> tuple[str, list[str], list[str], list[str]]:
    """Diff against the recorded baseline SHA (not HEAD, which the agent could move)."""
    ws.run_trusted("git add -A")
    status = ws.run_trusted(f"git diff --cached --name-status {base_sha}").output.strip().splitlines()
    patch = ws.run_trusted(f"git --no-pager diff --cached {base_sha}").output
    problems: list[str] = []
    files = [line.split("\t", 1)[1] for line in status if "\t" in line]
    added_tests: list[str] = []
    if not files:
        problems.append("agent produced no changes")
    for line in status:
        code, _, path = line.partition("\t")
        if not TEST_FILE.search(path):
            continue
        if code[0] == "A":
            added_tests.append(path)
        elif code[0] in "MD" and not opts.allow_test_edits:
            problems.append(f"modified/deleted existing test file `{path}` (test tampering guard)")
    if len(patch.splitlines()) > opts.max_diff_lines:
        problems.append(f"diff too large ({len(patch.splitlines())} lines > {opts.max_diff_lines})")
    return patch, files, problems, added_tests


def _fail_to_pass(
    ws: Workspace, opts: SolveOptions, base_sha: str, baseline_ok: bool, added_tests: list[str]
) -> tuple[str, str | None]:
    """Return (evidence, problem). Evidence that the change fixes something real.

    (a) baseline suite failed and the final suite passes (checked by the caller), or
    (b) tests the agent ADDED fail on the original code. We prove (b) by materialising the
        baseline commit in a temp dir, dropping only the new test files in, and running them.
    """
    if not opts.require_fail_to_pass:
        return "skipped (disabled)", None
    if not baseline_ok:
        return "baseline tests were failing and now pass", None
    if not added_tests:
        return "none", ("no regression evidence: the baseline suite was green and the agent added "
                        "no test that reproduces the issue")
    with tempfile.TemporaryDirectory() as tmp:
        tar = ws.run_trusted(f"git archive --format=tar {base_sha} -o {shlex.quote(tmp)}/base.tar")
        if not tar.ok:
            return "unknown", f"could not materialise baseline for fail-to-pass check: {tar.output}"
        root = Path(tmp) / "base"
        root.mkdir()
        with tarfile.open(Path(tmp) / "base.tar") as tf:
            tf.extractall(root, filter="data") if hasattr(tarfile, "data_filter") else tf.extractall(root)
        for rel in added_tests:
            dest = root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ws.root / rel, dest)
        files = " ".join(shlex.quote(f) for f in added_tests if f.endswith(".py"))
        res = Workspace(root).run_trusted(f"{opts.test_command} {files}", timeout=180)
    if res.ok:
        return "none", ("the added tests also pass on the original code, so they do not "
                        "demonstrate the fix")
    return "added tests fail before the fix and pass after it", None


def solve(opts: SolveOptions, llm: LLM) -> SolveReport:
    t0 = time.time()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    base = Path(opts.out_dir) / f"{stamp}-{_slug(opts.issue_title or opts.issue_body)}"
    run_dir, n = base, 1
    while run_dir.exists():  # never clobber a previous run
        n += 1
        run_dir = base.with_name(f"{base.name}-{n}")
    run_dir.mkdir(parents=True)
    tracer = Tracer(run_dir / "trace.jsonl", verbose=opts.verbose)
    branch = f"sweagent/{_slug(opts.issue_title or opts.issue_body)}-{stamp[-6:]}"

    tracer.emit("stage", message="preparing isolated workspace")
    ws = _prepare_workspace(Path(opts.repo), run_dir / "workspace", branch)
    base_sha = ws.run_trusted("git rev-parse HEAD").output.strip()

    tracer.emit("stage", message="running baseline tests")
    baseline = ws.run_trusted(opts.test_command, timeout=180)
    tracer.emit("baseline", ok=baseline.ok, output=baseline.output[:1500])

    tracer.emit("stage", message="agent investigating")
    agent = Agent(
        llm, build_tools(ws, opts.test_command), tracer,
        max_steps=opts.max_steps, token_budget=opts.token_budget,
    )
    result = agent.run(build_task_prompt(opts.issue_title, opts.issue_body, baseline.output))

    tracer.emit("stage", message="independent verification")
    final = ws.run_trusted(opts.test_command, timeout=180)
    patch, files, problems, added_tests = _policy_check(ws, opts, base_sha)
    evidence, f2p_problem = _fail_to_pass(ws, opts, base_sha, baseline.ok, added_tests)
    if f2p_problem and files:  # an empty patch is already reported above
        problems.append(f2p_problem)
    if not result.finished:
        problems.append(f"agent did not finish cleanly ({result.stop_reason})")
    if not final.ok:
        problems.append("tests fail after the change")
    verified = not problems

    report = SolveReport(
        verified=verified, agent=result, baseline_ok=baseline.ok, final_ok=final.ok,
        patch=patch, files_changed=files, problems=problems, run_dir=run_dir, workspace=ws.root,
        tool_counts=tracer.tool_counts(), duration_s=time.time() - t0, branch=branch,
        regression_evidence=evidence,
    )

    if verified and opts.open_pr:
        report.pr_url = _open_pr(ws, opts, report, branch, tracer)

    report.duration_s = time.time() - t0
    (run_dir / "patch.diff").write_text(patch)
    (run_dir / "report.md").write_text(render_markdown(report, opts.issue_title, opts.issue_body))
    (run_dir / "result.json").write_text(json.dumps(report.to_json(), indent=2))
    tracer.emit("stage", message=f"done, verified={verified}, artifacts in {run_dir}")
    return report


def _open_pr(ws: Workspace, opts: SolveOptions, r: SolveReport, branch: str, tracer: Tracer) -> str:
    if not opts.github_repo:
        raise ValueError("--github-repo is required to open a PR")
    gh = GitHubClient()
    base = opts.base_branch or gh.default_branch(opts.github_repo)
    title = opts.issue_title or "Fix: automated change"
    ws.run_trusted(f'git {GIT_ID} commit -q -m {json.dumps("fix: " + title[:60])}')
    tracer.emit("stage", message=f"pushing {branch}")
    gh.push(ws.root, opts.github_repo, branch)
    body = pr_body(
        r.agent.summary, opts.issue_number,
        "failing" if not r.baseline_ok else "passing", "passing",
        r.files_changed, r.agent.steps,
    )
    pr = gh.create_pull_request(opts.github_repo, f"fix: {title[:70]}", branch, base, body)
    tracer.emit("stage", message=f"draft PR opened: {pr['html_url']}")
    return pr["html_url"]


def _rank(r: SolveReport) -> tuple:
    """Lower is better: verified first, then green tests, smaller diff, fewer steps."""
    return (not r.verified, not r.final_ok, len(r.patch.splitlines()) or 10**9, r.agent.steps)


def solve_best_of_n(opts: SolveOptions, llm_factory: Callable[[int], LLM], n: int) -> list[SolveReport]:
    """Run n independent attempts and return them ranked best-first.

    Sampling several candidates and keeping the one the *tests* prefer (then the smallest diff)
    trades tokens for reliability: even a modest per-attempt success rate compounds.
    A PR is opened only for the winner, and only if it is verified.
    """
    if n < 1:
        raise ValueError("n must be >= 1")
    attempt_opts = replace(opts, open_pr=False)
    reports = [solve(attempt_opts, llm_factory(i)) for i in range(n)]
    reports.sort(key=_rank)
    best = reports[0]
    if opts.open_pr and best.verified:
        tracer = Tracer(best.run_dir / "trace_pr.jsonl", verbose=opts.verbose)
        best.pr_url = _open_pr(Workspace(best.workspace), opts, best, best.branch, tracer)
        (best.run_dir / "result.json").write_text(json.dumps(best.to_json(), indent=2))
    return reports
