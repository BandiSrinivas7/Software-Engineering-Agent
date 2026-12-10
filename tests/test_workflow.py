import json

import sweagent.workflow as wf
from conftest import ROOT
from sweagent.eval import load_issue
from sweagent.scripted import ScriptedLLM, oracle_llm
from sweagent.workflow import SolveOptions, solve

DEMO = ROOT / "examples" / "demo"


def opts(repo, tmp_path, **kw):
    title, body = load_issue(DEMO)
    return SolveOptions(repo=repo, issue_title=title, issue_body=body, out_dir=tmp_path / "runs", **kw)


def test_demo_end_to_end_verified(demo_repo, tmp_path):
    r = solve(opts(demo_repo, tmp_path), oracle_llm(DEMO / "oracle.json"))
    assert not r.baseline_ok and r.final_ok and r.verified
    assert r.files_changed == ["shop/pricing.py"]
    assert "percent / 100" in r.patch
    for artifact in ("trace.jsonl", "patch.diff", "report.md", "result.json"):
        assert (r.run_dir / artifact).exists()
    assert json.loads((r.run_dir / "result.json").read_text())["verified"] is True


def test_source_repo_is_never_modified(demo_repo, tmp_path):
    before = (demo_repo / "shop" / "pricing.py").read_text()
    solve(opts(demo_repo, tmp_path), oracle_llm(DEMO / "oracle.json"))
    assert (demo_repo / "shop" / "pricing.py").read_text() == before


def test_no_changes_not_verified(demo_repo, tmp_path):
    llm = ScriptedLLM([("", [("finish", {"summary": "I did nothing"})])])
    r = solve(opts(demo_repo, tmp_path), llm)
    assert not r.verified
    assert any("no changes" in p for p in r.problems) and any("tests fail" in p for p in r.problems)


def test_test_tampering_is_caught(demo_repo, tmp_path):
    """Agent 'fixes' the failure by weakening the test: must be rejected."""
    edit = {"path": "tests/test_pricing.py", "old_str": "== 80", "new_str": "== -100"}
    llm = ScriptedLLM([("", [("edit_file", edit)]), ("", [("finish", {"summary": "done"})])])
    r = solve(opts(demo_repo, tmp_path), llm)
    assert r.final_ok  # tests are green...
    assert not r.verified  # ...but the guard refuses it
    assert any("tampering" in p for p in r.problems)


def test_tampering_allowed_when_opted_in(demo_repo, tmp_path):
    edit = {"path": "tests/test_pricing.py", "old_str": "== 80", "new_str": "== -100"}
    llm = ScriptedLLM([("", [("edit_file", edit)]), ("", [("finish", {"summary": "d"})])])
    assert solve(opts(demo_repo, tmp_path, allow_test_edits=True), llm).verified


def test_agent_not_finishing_is_not_verified(demo_repo, tmp_path):
    fix = {"path": "shop/pricing.py", "old_str": "/ 10\n", "new_str": "/ 100\n"}
    llm = ScriptedLLM([("", [("edit_file", fix)])])  # then script exhausted, no finish
    r = solve(opts(demo_repo, tmp_path, max_steps=3), llm)
    assert r.final_ok and not r.verified


def test_diff_size_guard(demo_repo, tmp_path):
    big = {"path": "shop/extra.py", "content": "\n".join(f"x{i} = {i}" for i in range(50)) + "\n"}
    fix = {"path": "shop/pricing.py", "old_str": "/ 10\n", "new_str": "/ 100\n"}
    llm = ScriptedLLM([("", [("edit_file", fix)]), ("", [("write_file", big)]),
                       ("", [("finish", {"summary": "ok"})])])
    r = solve(opts(demo_repo, tmp_path, max_diff_lines=20), llm)
    assert any("too large" in p for p in r.problems)


def test_pr_only_opened_when_verified(demo_repo, tmp_path, monkeypatch):
    calls = {}

    class FakeGH:
        def default_branch(self, repo): return "main"
        def push(self, workdir, repo, branch): calls["push"] = (repo, branch)
        def create_pull_request(self, repo, title, head, base, body, draft=True):
            calls["pr"] = dict(repo=repo, title=title, head=head, base=base, body=body, draft=draft)
            return {"html_url": "https://github.com/o/r/pull/1"}

    monkeypatch.setattr(wf, "GitHubClient", FakeGH)
    o = opts(demo_repo, tmp_path, open_pr=True, github_repo="o/r", issue_number=7)

    bad = solve(o, ScriptedLLM([("", [("finish", {"summary": "nothing"})])]))
    assert not bad.verified and "pr" not in calls and bad.pr_url is None

    good = solve(o, oracle_llm(DEMO / "oracle.json"))
    assert good.pr_url.endswith("/pull/1")
    assert calls["pr"]["draft"] is True and "Closes #7" in calls["pr"]["body"]
    assert calls["push"][0] == "o/r"


def test_best_of_n_picks_the_verified_attempt(demo_repo, tmp_path):
    from sweagent.workflow import solve_best_of_n

    bad = lambda: ScriptedLLM([("", [("finish", {"summary": "gave up"})])])
    good = lambda: oracle_llm(DEMO / "oracle.json")
    factories = [bad, good, bad]
    reports = solve_best_of_n(opts(demo_repo, tmp_path), lambda i: factories[i](), 3)
    assert [r.verified for r in reports] == [True, False, False]
    assert len({r.run_dir for r in reports}) == 3


def test_best_of_n_prefers_smaller_diff(demo_repo, tmp_path):
    from sweagent.workflow import solve_best_of_n

    fix = {"path": "shop/pricing.py", "old_str": "/ 10\n", "new_str": "/ 100\n"}
    extra = {"path": "shop/note.py", "content": "# extra\nX = 1\nY = 2\n"}

    def big():
        return ScriptedLLM([("", [("edit_file", fix)]), ("", [("write_file", extra)]),
                            ("", [("finish", {"summary": "big"})])])

    def small():
        return ScriptedLLM([("", [("edit_file", fix)]), ("", [("finish", {"summary": "small"})])])

    reports = solve_best_of_n(opts(demo_repo, tmp_path), lambda i: [big, small][i](), 2)
    assert reports[0].agent.summary == "small"


def test_best_of_n_opens_pr_only_for_winner(demo_repo, tmp_path, monkeypatch):
    from sweagent.workflow import solve_best_of_n

    prs = []

    class FakeGH:
        def default_branch(self, repo): return "main"
        def push(self, workdir, repo, branch): pass
        def create_pull_request(self, *a, **k):
            prs.append(a)
            return {"html_url": "https://github.com/o/r/pull/9"}

    monkeypatch.setattr(wf, "GitHubClient", FakeGH)
    o = opts(demo_repo, tmp_path, open_pr=True, github_repo="o/r")
    reports = solve_best_of_n(o, lambda i: oracle_llm(DEMO / "oracle.json"), 2)
    assert len(prs) == 1 and reports[0].pr_url
