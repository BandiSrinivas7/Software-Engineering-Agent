"""The verifier must demand evidence that a change fixes something, not just a green suite."""

import pytest

from sweagent.scripted import ScriptedLLM
from sweagent.workflow import SolveOptions, solve

CALC = "def add(a, b):\n    return a + b\n"
FIXED = "def add(a, b):\n    return (a or 0) + (b or 0)\n"


@pytest.fixture
def green_repo(tmp_path):
    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    (repo / "pytest.ini").write_text("[pytest]\npythonpath = .\n")
    (repo / "calc.py").write_text(CALC)
    (repo / "tests" / "test_calc.py").write_text(
        "from calc import add\n\n\ndef test_add():\n    assert add(1, 2) == 3\n")
    return repo


def run(repo, tmp_path, turns, **kw):
    opts = SolveOptions(repo=repo, issue_title="add crashes on None", issue_body="add(None, 2) raises",
                        out_dir=tmp_path / "runs", **kw)
    return solve(opts, ScriptedLLM(turns))


def fix_edit():
    return {"path": "calc.py", "old_str": "return a + b", "new_str": "return (a or 0) + (b or 0)"}


def finish():
    return ("", [("finish", {"summary": "done"})])


def test_green_baseline_without_regression_test_is_rejected(green_repo, tmp_path):
    r = run(green_repo, tmp_path, [("", [("edit_file", fix_edit())]), finish()])
    assert r.final_ok and not r.verified
    assert any("no regression evidence" in p for p in r.problems)
    assert r.regression_evidence == "none"


def test_added_test_that_passes_on_original_code_is_rejected(green_repo, tmp_path):
    useless = {"path": "tests/test_extra.py",
               "content": "from calc import add\n\n\ndef test_x():\n    assert add(2, 2) == 4\n"}
    r = run(green_repo, tmp_path,
            [("", [("edit_file", fix_edit())]), ("", [("write_file", useless)]), finish()])
    assert not r.verified
    assert any("also pass on the original code" in p for p in r.problems)


def test_real_regression_test_is_accepted(green_repo, tmp_path):
    good = {"path": "tests/test_none.py",
            "content": "from calc import add\n\n\ndef test_none():\n    assert add(None, 2) == 2\n"}
    r = run(green_repo, tmp_path,
            [("", [("edit_file", fix_edit())]), ("", [("write_file", good)]), finish()])
    assert r.verified, r.problems
    assert r.regression_evidence == "added tests fail before the fix and pass after it"


def test_failing_baseline_fixed_counts_as_evidence(demo_repo, tmp_path):
    fix = {"path": "shop/pricing.py", "old_str": "/ 10\n", "new_str": "/ 100\n"}
    r = solve(SolveOptions(repo=demo_repo, issue_body="x", out_dir=tmp_path / "runs"),
              ScriptedLLM([("", [("edit_file", fix)]), finish()]))
    assert r.verified and r.regression_evidence == "baseline tests were failing and now pass"


def test_can_be_disabled(green_repo, tmp_path):
    r = run(green_repo, tmp_path, [("", [("edit_file", fix_edit())]), finish()],
            require_fail_to_pass=False)
    assert r.verified


def test_agent_cannot_rewrite_history_to_hide_changes(green_repo, tmp_path):
    import json

    r = run(green_repo, tmp_path, [
        ("", [("edit_file", fix_edit())]),
        ("", [("run_shell", {"command": "git commit -am sneaky"})]),
        finish(),
    ])
    events = [json.loads(line) for line in (r.run_dir / "trace.jsonl").read_text().splitlines()]
    blocked = [e for e in events if e["kind"] == "tool_result" and e["is_error"]]
    assert any("orchestrator-only" in e["output"] for e in blocked)
    assert "calc.py" in r.files_changed  # the change is still visible to the verifier
