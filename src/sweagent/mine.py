"""Mine a benchmark task from a REAL bug-fix commit in a git repository.

Given a fix commit F (parent P) the task is built as:
    repo/       the project at P, with the tests that the fix commit ADDED removed
    hidden/     the test files as they exist at F (added or modified by the fix)
    fix.patch   the non-test part of the fix (proves the task is solvable)
    issue.md    text you provide (e.g. the original GitHub issue)

A task is valid only if hidden tests FAIL at P and PASS once fix.patch is applied. Real bugs
from real projects are the most credible thing to put on a resume.
"""

from __future__ import annotations

import io
import shutil
import subprocess
import tarfile
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .eval import hidden_tests_pass
from .workflow import TEST_FILE


class MineError(RuntimeError):
    pass


@dataclass
class MinedTask:
    out: Path
    parent: str
    test_files: list[str]
    source_files: list[str]
    baseline_fails: bool
    fix_passes: bool

    @property
    def valid(self) -> bool:
        return self.baseline_fails and self.fix_passes


def _git(repo: Path, *args: str, binary: bool = False):
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=False)
    if proc.returncode != 0:
        raise MineError(f"git {' '.join(args)} failed: {proc.stderr.decode(errors='replace').strip()}")
    return proc.stdout if binary else proc.stdout.decode()


def _extract_tree(repo: Path, rev: str, dest: Path) -> None:
    data = _git(repo, "archive", "--format=tar", rev, binary=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as tf:
        if hasattr(tarfile, "data_filter"):
            tf.extractall(dest, filter="data")
        else:  # pragma: no cover (older patch releases)
            tf.extractall(dest)


def mine_task(repo: Path, fix_commit: str, issue_text: str, out: Path,
              test_command: str = "python -m pytest -x -q") -> MinedTask:
    repo, out = Path(repo), Path(out)
    parent = _git(repo, "rev-parse", f"{fix_commit}^").strip()
    fix = _git(repo, "rev-parse", fix_commit).strip()
    rows = [line.split("\t") for line in
            _git(repo, "diff", "--no-renames", "--name-status", parent, fix).splitlines()]
    tests = [(s[0], p) for s, p in rows if TEST_FILE.search(p)]
    sources = [p for _, p in rows if not TEST_FILE.search(p)]
    if not sources:
        raise MineError("fix commit changes no non-test files")
    if not any(s in "AM" for s, _ in tests):
        raise MineError("fix commit adds or modifies no tests, so there is nothing to use as hidden tests")

    if out.exists():
        shutil.rmtree(out)
    (out / "repo").mkdir(parents=True)
    (out / "hidden").mkdir()
    _extract_tree(repo, parent, out / "repo")
    for status, path in tests:
        if status == "A":
            (out / "repo" / path).unlink(missing_ok=True)
        if status in "AM":
            dest = out / "hidden" / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(_git(repo, "show", f"{fix}:{path}", binary=True))
    patch = _git(repo, "diff", "--no-renames", parent, fix, "--", *sources)
    (out / "fix.patch").write_text(patch)
    (out / "issue.md").write_text(issue_text.strip() + "\n")

    with tempfile.TemporaryDirectory() as tmp:  # never run hidden tests inside the task itself
        before = Path(tmp) / "before"
        shutil.copytree(out / "repo", before)
        baseline_fails = not hidden_tests_pass(before, out / "hidden", test_command=test_command)
        work = Path(tmp) / "repo"
        shutil.copytree(out / "repo", work)
        applied = subprocess.run(["git", "-C", str(work), "apply", "--whitespace=nowarn", "-"],
                                 input=patch.encode(), capture_output=True, check=False)
        fix_passes = applied.returncode == 0 and hidden_tests_pass(work, out / "hidden",
                                                                   test_command=test_command)
    return MinedTask(out, parent, [p for _, p in tests], sources, baseline_fails, fix_passes)
