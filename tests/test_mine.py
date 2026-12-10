import subprocess

import pytest

from sweagent.mine import MineError, mine_task


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                   check=True, capture_output=True)


@pytest.fixture
def project(tmp_path):
    repo = tmp_path / "proj"
    (repo / "tests").mkdir(parents=True)
    (repo / "pytest.ini").write_text("[pytest]\npythonpath = .\n")
    (repo / "mathx.py").write_text("def half(n):\n    return n // 3\n")
    (repo / "tests" / "test_old.py").write_text(
        "from mathx import half\n\n\ndef test_old():\n    assert half(0) == 0\n")
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "initial")
    # the bug fix commit: fixes source + adds a regression test
    (repo / "mathx.py").write_text("def half(n):\n    return n // 2\n")
    (repo / "tests" / "test_half.py").write_text(
        "from mathx import half\n\n\ndef test_half():\n    assert half(10) == 5\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "fix half")
    return repo


def test_mine_valid_task(project, tmp_path):
    t = mine_task(project, "HEAD", "half() is wrong\nhalf(10) returns 3", tmp_path / "task")
    assert t.valid and t.source_files == ["mathx.py"]
    assert not (tmp_path / "task" / "repo" / "tests" / "test_half.py").exists()  # hidden from agent
    assert (tmp_path / "task" / "hidden" / "tests" / "test_half.py").exists()
    assert "n // 2" in (tmp_path / "task" / "fix.patch").read_text()
    assert "// 3" in (tmp_path / "task" / "repo" / "mathx.py").read_text()  # buggy parent state


def test_mined_task_runs_in_eval_harness(project, tmp_path):
    """The mined task is consumable by the same harness as the hand-written ones."""
    from sweagent.eval import baseline_hidden_fails

    mine_task(project, "HEAD", "bug", tmp_path / "task")
    assert baseline_hidden_fails(tmp_path / "task")


def test_commit_without_tests_is_rejected(project, tmp_path):
    (project / "mathx.py").write_text("def half(n):\n    return n / 2\n")
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "no test change")
    with pytest.raises(MineError, match="no tests"):
        mine_task(project, "HEAD", "x", tmp_path / "t2")


def test_commit_without_source_changes_is_rejected(project, tmp_path):
    (project / "tests" / "test_more.py").write_text("def test_x():\n    assert True\n")
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "only tests")
    with pytest.raises(MineError, match="non-test"):
        mine_task(project, "HEAD", "x", tmp_path / "t3")
