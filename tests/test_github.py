import pytest

from sweagent.github import GitHubClient, GitHubError, _mask, parse_issue_ref, pr_body


def test_parse_issue_ref():
    assert parse_issue_ref("acme/widgets#42") == ("acme/widgets", 42)
    with pytest.raises(GitHubError):
        parse_issue_ref("not-a-ref")


def test_requires_token(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    with pytest.raises(GitHubError):
        GitHubClient()


def test_token_masked():
    assert "ghp_secret" not in _mask("fatal: auth ghp_secret failed", "ghp_secret")


def test_create_pr_payload(monkeypatch):
    sent = {}
    gh = GitHubClient(token="t")
    monkeypatch.setattr(gh, "_request", lambda m, p, b=None: sent.update(m=m, p=p, b=b) or {})
    gh.create_pull_request("o/r", "title", "feat", "main", "body")
    assert sent["m"] == "POST" and sent["p"] == "/repos/o/r/pulls"
    assert sent["b"]["draft"] is True and sent["b"]["head"] == "feat"


def test_pr_body_contents():
    body = pr_body("Fixed it", 3, "failing", "passing", ["a.py"], 7)
    assert "Closes #3" in body and "`a.py`" in body and "draft" in body
