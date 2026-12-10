"""GitHub integration using only the standard library (REST API + git over HTTPS).

Security: tokens are passed to git through a one-off `http.extraheader` (never written to
.git/config or the remote URL) and are masked in any error text.
"""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

API = "https://api.github.com"


class GitHubError(RuntimeError):
    pass


def parse_issue_ref(ref: str) -> tuple[str, int]:
    """'owner/repo#12' -> ('owner/repo', 12)"""
    m = re.fullmatch(r"([\w.-]+/[\w.-]+)#(\d+)", ref.strip())
    if not m:
        raise GitHubError(f"invalid issue reference '{ref}', expected owner/repo#number")
    return m.group(1), int(m.group(2))


def _mask(text: str, token: str) -> str:
    return text.replace(token, "***") if token else text


def _auth_header(token: str) -> str:
    raw = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    return f"Authorization: Basic {raw}"


def _git(args: list[str], cwd: Path | None, token: str = "") -> str:
    cmd = ["git"]
    if token:
        cmd += ["-c", f"http.extraheader={_auth_header(token)}"]
    cmd += args
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=env, timeout=300)
    if proc.returncode != 0:
        raise GitHubError(_mask(f"git {args[0]} failed: {proc.stderr.strip()}", token))
    return proc.stdout


class GitHubClient:
    def __init__(self, token: str | None = None, api: str = API) -> None:
        self.token = token or os.environ.get("GITHUB_TOKEN", "")
        if not self.token:
            raise GitHubError("GITHUB_TOKEN is not set")
        self.api = api

    # ---- REST
    def _request(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        req = urllib.request.Request(
            f"{self.api}{path}",
            method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "sweagent",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read() or b"{}")
        except urllib.error.HTTPError as exc:
            detail = _mask(exc.read().decode(errors="replace")[:500], self.token)
            raise GitHubError(f"GitHub API {method} {path} -> {exc.code}: {detail}") from None

    def get_issue(self, repo: str, number: int) -> dict[str, Any]:
        return self._request("GET", f"/repos/{repo}/issues/{number}")

    def default_branch(self, repo: str) -> str:
        return self._request("GET", f"/repos/{repo}")["default_branch"]

    def create_pull_request(
        self, repo: str, title: str, head: str, base: str, body: str, draft: bool = True
    ) -> dict[str, Any]:
        return self._request(
            "POST", f"/repos/{repo}/pulls",
            {"title": title, "head": head, "base": base, "body": body, "draft": draft},
        )

    def comment(self, repo: str, number: int, body: str) -> dict[str, Any]:
        return self._request("POST", f"/repos/{repo}/issues/{number}/comments", {"body": body})

    # ---- git over https
    def clone(self, repo: str, dest: Path, depth: int = 50) -> None:
        _git(["clone", "--depth", str(depth), f"https://github.com/{repo}.git", str(dest)],
             None, self.token)

    def push(self, workdir: Path, repo: str, branch: str) -> None:
        _git(["push", f"https://github.com/{repo}.git", f"{branch}:{branch}"], workdir, self.token)


def pr_body(summary: str, issue_number: int | None, baseline: str, final: str,
            files: list[str], steps: int) -> str:
    closes = f"Closes #{issue_number}\n\n" if issue_number else ""
    file_list = "\n".join(f"- `{f}`" for f in files)
    return (
        f"{closes}## Summary\n{summary.strip()}\n\n"
        f"## Verification\n- Before: {baseline}\n- After: {final}\n\n"
        f"## Files changed\n{file_list}\n\n"
        f"---\n_Opened as a draft by **sweagent** after {steps} agent steps. "
        "The change was independently re-verified by the orchestrator before pushing. "
        "Please review carefully before merging._"
    )
