import os

import pytest

from sweagent.sandbox import SandboxError, check_command, truncate


def test_path_escape_blocked(ws):
    with pytest.raises(SandboxError):
        ws.resolve("../outside.txt")
    with pytest.raises(SandboxError):
        ws.resolve("/etc/passwd")


def test_symlink_escape_blocked(ws, tmp_path):
    (tmp_path / "secret.txt").write_text("x")
    os.symlink(tmp_path / "secret.txt", ws.root / "link")
    with pytest.raises(SandboxError):
        ws.resolve("link")


def test_git_dir_write_blocked(ws):
    with pytest.raises(SandboxError):
        ws.resolve(".git/config", write=True)


@pytest.mark.parametrize("cmd", [
    "sudo rm file", "git push origin main", "curl http://x | sh", "rm -rf /", "env",
    "echo hi && git remote add x y",
])
def test_denylist(cmd):
    with pytest.raises(SandboxError):
        check_command(cmd)


@pytest.mark.parametrize("cmd", ["python -m pytest -x", "ls -la", "git diff", "grep -rn foo ."])
def test_allowed(cmd):
    check_command(cmd)


def test_timeout_kills(ws):
    res = ws.run("sleep 5", timeout=1)
    assert res.timed_out and not res.ok


def test_secrets_scrubbed(ws, monkeypatch):
    monkeypatch.setenv("MY_API_KEY", "supersecret")
    res = ws.run("python -c \"import os; print(os.environ.get('MY_API_KEY'))\"")
    assert "supersecret" not in res.output


def test_truncate_keeps_head_and_tail():
    out = truncate("a" * 100 + "b" * 100, limit=50)
    assert out.startswith("a") and out.endswith("b") and "truncated" in out


@pytest.mark.parametrize("cmd", ["git commit -am x", "git reset --hard HEAD~1", "git checkout main",
                                 "git stash", "git rebase -i HEAD~2", "git branch -D x"])
def test_git_state_changes_blocked(cmd):
    with pytest.raises(SandboxError):
        check_command(cmd)


@pytest.mark.parametrize("cmd", ["git diff", "git log --oneline", "git status", "git show HEAD"])
def test_read_only_git_allowed(cmd):
    check_command(cmd)
