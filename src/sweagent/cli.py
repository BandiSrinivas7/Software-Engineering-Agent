"""Command line interface.

    sweagent demo                                   # offline end-to-end demo (no API key)
    sweagent solve --repo . --issue-file issue.md   # fix an issue in a local repo with Claude
    sweagent solve --github owner/repo#12 --open-pr # clone, fix, verify, open a draft PR
    sweagent eval --tasks benchmarks/tasks          # measure resolve rate
    sweagent solve ... --samples 3                  # best-of-N attempts
    sweagent dashboard --runs sweagent-runs         # static HTML dashboard
    sweagent mine-task --repo . --fix-commit SHA ... # real-bug benchmark task
    sweagent doctor [--live]                        # preflight checks
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from .dashboard import build_dashboard
from .doctor import render, run_checks
from .eval import load_issue, oracle_factory, run_eval, save, summarize
from .github import GitHubClient, parse_issue_ref
from .llm import LLM, AnthropicLLM
from .mine import MineError, mine_task
from .scripted import oracle_llm
from .workflow import SolveOptions, solve, solve_best_of_n

ROOT = Path(__file__).resolve().parents[2]


def _llm(kind: str, oracle: Path | None = None) -> LLM:
    if kind == "oracle":
        if not oracle:
            sys.exit("--llm oracle requires --oracle <oracle.json>")
        return oracle_llm(oracle)
    return AnthropicLLM()


def _print_outcome(r) -> int:
    print("\n" + "=" * 64)
    print(f"{'VERIFIED' if r.verified else 'NOT VERIFIED'} | steps={r.agent.steps} "
          f"tokens={r.agent.usage.total:,} | {r.duration_s:.1f}s")
    for p in r.problems:
        print(f"  problem: {p}")
    print(f"files changed: {', '.join(r.files_changed) or '-'}")
    print(f"artifacts: {r.run_dir}")
    if r.pr_url:
        print(f"draft PR: {r.pr_url}")
    return 0 if r.verified else 1


def cmd_demo(args: argparse.Namespace) -> int:
    task = ROOT / "examples" / "demo"
    if not task.exists():
        sys.exit("demo data not found; run from a source checkout (pip install -e .)")
    title, body = load_issue(task)
    r = solve(SolveOptions(repo=task / "repo", issue_title=title, issue_body=body,
                           out_dir=Path(args.out), verbose=True),
              oracle_llm(task / "oracle.json"))
    return _print_outcome(r)


def cmd_solve(args: argparse.Namespace) -> int:
    title, body, number, gh_repo = args.title or "", "", None, args.github_repo
    repo = Path(args.repo) if args.repo else None
    if args.github:
        gh_repo, number = parse_issue_ref(args.github)
        gh = GitHubClient()
        issue = gh.get_issue(gh_repo, number)
        title, body = issue["title"], issue.get("body") or ""
        repo = Path(tempfile.mkdtemp(prefix="sweagent-clone-")) / "repo"
        print(f"cloning {gh_repo} ...", file=sys.stderr)
        gh.clone(gh_repo, repo)
    elif args.issue_file:
        title2, body = load_issue(Path(args.issue_file))
        title = title or title2
    elif args.issue_text:
        body = args.issue_text
    if not repo or not body:
        sys.exit("provide --repo with --issue-file/--issue-text, or --github owner/repo#N")
    opts = SolveOptions(
        repo=repo, issue_title=title, issue_body=body, out_dir=Path(args.out),
        test_command=args.test_cmd, max_steps=args.max_steps,
        allow_test_edits=args.allow_test_edits, open_pr=args.open_pr,
        github_repo=gh_repo, issue_number=number, verbose=not args.quiet,
    )
    oracle = Path(args.oracle) if args.oracle else None
    if args.samples > 1:
        reports = solve_best_of_n(opts, lambda _i: _llm(args.llm, oracle), args.samples)
        print(f"\nbest-of-{args.samples}: " + ", ".join(
            f"{'ok' if r.verified else 'fail'}({len(r.patch.splitlines())}L)" for r in reports))
        return _print_outcome(reports[0])
    return _print_outcome(solve(opts, _llm(args.llm, oracle)))


def cmd_eval(args: argparse.Namespace) -> int:
    factory = oracle_factory if args.llm == "oracle" else (lambda _t: AnthropicLLM())
    results = run_eval(Path(args.tasks), factory, Path(args.out), args.max_steps, args.limit,
                       verbose=args.verbose, only_with_oracle=args.llm == "oracle")
    save(results, Path(args.out))
    print(summarize(results))
    return 0


def cmd_mine(args: argparse.Namespace) -> int:
    text = Path(args.issue_file).read_text() if args.issue_file else args.issue_text
    if not text:
        sys.exit("provide --issue-file or --issue-text (the original bug report)")
    try:
        t = mine_task(Path(args.repo), args.fix_commit, text, Path(args.out), args.test_cmd)
    except MineError as exc:
        sys.exit(f"cannot mine task: {exc}")
    print(f"task written to {t.out}")
    print(f"  hidden tests fail before fix: {t.baseline_fails}")
    print(f"  hidden tests pass with fix.patch: {t.fix_passes}")
    print("  VALID" if t.valid else "  INVALID: fix the task or pick another commit")
    return 0 if t.valid else 1


def cmd_doctor(args: argparse.Namespace) -> int:
    text, healthy = render(run_checks(live=args.live))
    print(text)
    return 0 if healthy else 1


def cmd_dashboard(args: argparse.Namespace) -> int:
    out = Path(args.out)
    out.write_text(build_dashboard(Path(args.runs)))
    print(f"wrote {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="sweagent", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("demo", help="offline end-to-end demo using a scripted model")
    d.add_argument("--out", default="sweagent-runs")
    d.set_defaults(fn=cmd_demo)

    s = sub.add_parser("solve", help="resolve an issue")
    s.add_argument("--repo")
    s.add_argument("--issue-file")
    s.add_argument("--issue-text")
    s.add_argument("--title")
    s.add_argument("--github", help="owner/repo#number: fetch the issue and clone the repo")
    s.add_argument("--github-repo", help="owner/repo to open the PR against")
    s.add_argument("--open-pr", action="store_true", help="push and open a DRAFT PR if verified")
    s.add_argument("--llm", choices=["anthropic", "oracle"], default="anthropic")
    s.add_argument("--oracle")
    s.add_argument("--test-cmd", default="python -m pytest -x -q")
    s.add_argument("--max-steps", type=int, default=30)
    s.add_argument("--samples", type=int, default=1, help="best-of-N: run N attempts, keep the best")
    s.add_argument("--allow-test-edits", action="store_true")
    s.add_argument("--out", default="sweagent-runs")
    s.add_argument("--quiet", action="store_true")
    s.set_defaults(fn=cmd_solve)

    e = sub.add_parser("eval", help="run the benchmark suite")
    e.add_argument("--tasks", default=str(ROOT / "benchmarks" / "tasks"))
    e.add_argument("--llm", choices=["anthropic", "oracle"], default="anthropic")
    e.add_argument("--out", default="eval-results")
    e.add_argument("--max-steps", type=int, default=30)
    e.add_argument("--limit", type=int)
    e.add_argument("--verbose", action="store_true")
    e.set_defaults(fn=cmd_eval)

    m = sub.add_parser("mine-task", help="build a benchmark task from a real bug-fix commit")
    m.add_argument("--repo", required=True, help="local git clone of the project")
    m.add_argument("--fix-commit", required=True, help="commit that fixed the bug and added tests")
    m.add_argument("--issue-file")
    m.add_argument("--issue-text")
    m.add_argument("--out", required=True, help="e.g. benchmarks/tasks/r1_flask_bug")
    m.add_argument("--test-cmd", default="python -m pytest -q")
    m.set_defaults(fn=cmd_mine)

    c = sub.add_parser("doctor", help="preflight checks (add --live for one real API call)")
    c.add_argument("--live", action="store_true")
    c.set_defaults(fn=cmd_doctor)

    b = sub.add_parser("dashboard", help="build a static HTML dashboard from past runs")
    b.add_argument("--runs", default="sweagent-runs")
    b.add_argument("--out", default="dashboard.html")
    b.set_defaults(fn=cmd_dashboard)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
