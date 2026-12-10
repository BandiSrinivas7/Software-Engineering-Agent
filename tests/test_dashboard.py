from conftest import ROOT
from sweagent.dashboard import build_dashboard
from sweagent.eval import load_issue
from sweagent.scripted import ScriptedLLM, oracle_llm
from sweagent.workflow import SolveOptions, solve

DEMO = ROOT / "examples" / "demo"


def test_dashboard_renders_runs_and_escapes_html(demo_repo, tmp_path):
    runs = tmp_path / "runs"
    title, body = load_issue(DEMO)
    solve(SolveOptions(repo=demo_repo, issue_title=title, issue_body=body, out_dir=runs),
          oracle_llm(DEMO / "oracle.json"))
    solve(SolveOptions(repo=demo_repo, issue_title="<script>alert(1)</script>", issue_body="x",
                       out_dir=runs),
          ScriptedLLM([("", [("finish", {"summary": "nothing"})])]))
    html = build_dashboard(runs)
    assert "Verified" in html and "1/2" in html and "edit_file" in html
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html


def test_dashboard_empty(tmp_path):
    assert "No runs found" in build_dashboard(tmp_path)
