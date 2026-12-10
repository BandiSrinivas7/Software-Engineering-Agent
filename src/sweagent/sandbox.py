"""Workspace sandbox: path confinement, command policy, resource limits.

Defence in depth for running model-chosen commands:
  1. All file paths are resolved and must stay inside the workspace root.
  2. Writes to .git are blocked (the orchestrator owns git history).
  3. Shell commands pass a denylist policy (no sudo, no pushes, no pipe-to-shell...).
  4. Subprocesses get a scrubbed environment (no API keys / tokens leak in).
  5. Wall-clock timeout kills the whole process group; CPU/memory rlimits on POSIX.
  6. Output is truncated (head + tail) to protect the context window.

For untrusted repos, additionally run the whole agent inside the provided Docker image.
"""

from __future__ import annotations

import os
import re
import signal
import subprocess
from dataclasses import dataclass
from pathlib import Path

MAX_OUTPUT_CHARS = 8000

DENY_PATTERNS: list[tuple[str, str]] = [
    (r"\bsudo\b", "privilege escalation"),
    (r"\brm\s+(-\w+\s+)*(/|~|\*|\.\.)(\s|$)", "destructive delete outside workspace"),
    (r"\bgit\s+(push|remote|config|credential)\b", "git remote/credential operations are orchestrator-only"),
    (r"\bgit\s+(commit|reset|checkout|switch|stash|rebase|clean|tag|branch|worktree|restore)\b",
     "git history/state is orchestrator-only (use edit_file, git_diff)"),
    (r"(curl|wget)[^|;]*\|\s*(ba)?sh", "pipe-to-shell"),
    (r":\(\)\s*\{", "fork bomb"),
    (r"\b(mkfs|shutdown|reboot|halt)\b", "system command"),
    (r"\bdd\s+if=", "raw disk access"),
    (r"\bchmod\s+(-R\s+)?[0-7]*7[0-7]*\s+/", "permission change on root"),
    (r"\b(printenv|env)\b\s*($|[|;&])", "environment dump"),
    (r"\.git/(config|hooks)", "git internals are protected"),
]

SECRET_ENV = re.compile(r"(TOKEN|SECRET|KEY|PASSWORD|CREDENTIAL)", re.IGNORECASE)


class SandboxError(Exception):
    """Raised when an action violates the sandbox policy."""


@dataclass
class CommandResult:
    command: str
    returncode: int
    output: str
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and not self.timed_out

    def render(self) -> str:
        status = "TIMED OUT" if self.timed_out else f"exit code {self.returncode}"
        return f"$ {self.command}\n[{status}]\n{self.output}"


def truncate(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    if len(text) <= limit:
        return text
    half = limit // 2
    omitted = len(text) - limit
    return f"{text[:half]}\n... [{omitted} chars truncated] ...\n{text[-half:]}"


def check_command(command: str) -> None:
    for pattern, reason in DENY_PATTERNS:
        if re.search(pattern, command):
            raise SandboxError(f"command blocked by policy ({reason})")


def clean_env() -> dict[str, str]:
    # Drop secrets. GIT_CONFIG_* is dropped as a *group* (COUNT/KEY_n/VALUE_n must stay consistent).
    env = {
        k: v for k, v in os.environ.items()
        if not SECRET_ENV.search(k) and not k.startswith("GIT_CONFIG")
    }
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["CI"] = "1"
    env["GIT_TERMINAL_PROMPT"] = "0"
    return env


class Workspace:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()
        if not self.root.is_dir():
            raise SandboxError(f"workspace root does not exist: {self.root}")

    def resolve(self, rel: str, *, write: bool = False) -> Path:
        candidate = (self.root / rel).resolve()
        try:
            relative = candidate.relative_to(self.root)
        except ValueError:
            raise SandboxError(f"path escapes workspace: {rel}") from None
        if write and relative.parts and relative.parts[0] == ".git":
            raise SandboxError("writing inside .git is not allowed")
        return candidate

    def relpath(self, path: Path) -> str:
        return str(path.resolve().relative_to(self.root))

    def run(self, command: str, timeout: int = 90) -> CommandResult:
        check_command(command)
        return self._run(command, timeout)

    def run_trusted(self, command: str, timeout: int = 90) -> CommandResult:
        """For orchestrator commands (tests, git) that skip the model-facing denylist."""
        return self._run(command, timeout)

    def _run(self, command: str, timeout: int) -> CommandResult:
        def limits() -> None:  # POSIX only
            import resource

            resource.setrlimit(resource.RLIMIT_CPU, (timeout * 2, timeout * 2))
            resource.setrlimit(resource.RLIMIT_AS, (4 * 1024**3, 4 * 1024**3))
            os.setsid()

        proc = subprocess.Popen(
            command,
            shell=True,
            cwd=self.root,
            env=clean_env(),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            preexec_fn=limits if os.name == "posix" else None,
        )
        try:
            out, _ = proc.communicate(timeout=timeout)
            return CommandResult(command, proc.returncode, truncate(out or ""))
        except subprocess.TimeoutExpired:
            if os.name == "posix":
                os.killpg(proc.pid, signal.SIGKILL)
            else:
                proc.kill()
            out, _ = proc.communicate()
            return CommandResult(command, -9, truncate(out or ""), timed_out=True)
