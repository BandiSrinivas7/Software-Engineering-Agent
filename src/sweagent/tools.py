"""Tools exposed to the agent. Each tool = JSON schema + a sandboxed Python function.

Design notes:
  * Tools never raise to the model: failures come back as readable error strings so the
    agent can recover (see Agent._execute).
  * edit_file requires a *unique* match and rejects edits that break Python syntax, which
    removes a large class of "blind edit" failures.
  * The agent cannot push or open PRs. That is deliberately the orchestrator's job, after
    independent verification (see workflow.py).
"""

from __future__ import annotations

import ast
import fnmatch
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .repomap import build_repo_map
from .sandbox import SandboxError, Workspace, truncate

SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", ".pytest_cache", ".mypy_cache"}
MAX_READ_LINES = 400
MAX_MATCHES = 60


class ToolError(Exception):
    """A recoverable tool failure whose message is shown to the model."""


@dataclass
class Tool:
    name: str
    description: str
    schema: dict[str, Any]
    fn: Callable[[dict[str, Any]], str]

    def spec(self) -> dict[str, Any]:
        return {"name": self.name, "description": self.description, "input_schema": self.schema}


def _obj(props: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": required}


def build_tools(ws: Workspace, test_command: str = "python -m pytest -x -q") -> dict[str, Tool]:
    def iter_files(base: str = "."):
        root = ws.resolve(base)
        if root.is_file():
            yield root
            return
        for path in sorted(root.rglob("*")):
            if any(part in SKIP_DIRS for part in path.relative_to(ws.root).parts):
                continue
            if path.is_file():
                yield path

    def list_dir(args: dict[str, Any]) -> str:
        base = ws.resolve(args.get("path", "."))
        if not base.is_dir():
            raise ToolError(f"not a directory: {args.get('path')}")
        depth = int(args.get("depth", 2))
        lines: list[str] = []

        def walk(d, level: int) -> None:
            for child in sorted(d.iterdir()):
                if child.name in SKIP_DIRS:
                    continue
                lines.append("  " * level + child.name + ("/" if child.is_dir() else ""))
                if child.is_dir() and level + 1 < depth:
                    walk(child, level + 1)

        walk(base, 0)
        return truncate("\n".join(lines) or "(empty)")

    def read_file(args: dict[str, Any]) -> str:
        path = ws.resolve(args["path"])
        if not path.is_file():
            raise ToolError(f"file not found: {args['path']}")
        try:
            lines = path.read_text().splitlines()
        except UnicodeDecodeError:
            raise ToolError("binary file, cannot read as text") from None
        start = max(1, int(args.get("start_line", 1)))
        end = min(len(lines), int(args.get("end_line", start + MAX_READ_LINES - 1)))
        if end - start + 1 > MAX_READ_LINES:
            end = start + MAX_READ_LINES - 1
        numbered = [f"{i:>5}  {lines[i - 1]}" for i in range(start, end + 1)]
        footer = f"\n[showing {start}-{end} of {len(lines)} lines]"
        return "\n".join(numbered) + footer

    def search_code(args: dict[str, Any]) -> str:
        try:
            pattern = re.compile(args["pattern"], re.IGNORECASE if args.get("ignore_case") else 0)
        except re.error as exc:
            raise ToolError(f"invalid regex: {exc}") from None
        glob = args.get("glob", "*")
        hits: list[str] = []
        for path in iter_files(args.get("path", ".")):
            if not fnmatch.fnmatch(path.name, glob):
                continue
            try:
                for n, line in enumerate(path.read_text().splitlines(), 1):
                    if pattern.search(line):
                        hits.append(f"{ws.relpath(path)}:{n}: {line.strip()[:200]}")
                        if len(hits) >= MAX_MATCHES:
                            hits.append(f"[stopped at {MAX_MATCHES} matches, refine your query]")
                            return "\n".join(hits)
            except UnicodeDecodeError:
                continue
        return "\n".join(hits) or "no matches"

    def _check_python(path, content: str) -> None:
        if path.suffix == ".py":
            try:
                ast.parse(content)
            except SyntaxError as exc:
                raise ToolError(
                    f"edit rejected, result is not valid Python: {exc.msg} (line {exc.lineno})"
                ) from None

    def edit_file(args: dict[str, Any]) -> str:
        path = ws.resolve(args["path"], write=True)
        if not path.is_file():
            raise ToolError(f"file not found: {args['path']}")
        old, new = args["old_str"], args["new_str"]
        content = path.read_text()
        count = content.count(old)
        if count == 0:
            raise ToolError("old_str not found. Re-read the file; whitespace must match exactly.")
        if count > 1:
            raise ToolError(f"old_str matches {count} places; include more context to be unique.")
        updated = content.replace(old, new, 1)
        _check_python(path, updated)
        path.write_text(updated)
        return f"edited {args['path']} (1 replacement)"

    def write_file(args: dict[str, Any]) -> str:
        path = ws.resolve(args["path"], write=True)
        _check_python(path, args["content"])
        path.parent.mkdir(parents=True, exist_ok=True)
        existed = path.exists()
        path.write_text(args["content"])
        return f"{'overwrote' if existed else 'created'} {args['path']}"

    def run_tests(args: dict[str, Any]) -> str:
        cmd = args.get("command") or test_command
        return ws.run(cmd, timeout=int(args.get("timeout", 120))).render()

    def run_shell(args: dict[str, Any]) -> str:
        return ws.run(args["command"], timeout=int(args.get("timeout", 60))).render()

    def git_diff(_: dict[str, Any]) -> str:
        res = ws.run_trusted("git --no-pager diff HEAD")
        return res.output or "(no changes)"

    def repo_map(_: dict[str, Any]) -> str:
        return build_repo_map(ws.root)

    def finish(args: dict[str, Any]) -> str:
        return args.get("summary", "")

    path_prop = {"type": "string", "description": "Path relative to the repository root"}
    tools = [
        Tool(
            "list_dir",
            "List files and directories. Use first to orient yourself in the repo.",
            _obj({"path": path_prop, "depth": {"type": "integer"}}, []),
            list_dir,
        ),
        Tool(
            "read_file",
            "Read a file with line numbers. Use start_line/end_line for large files.",
            _obj(
                {"path": path_prop, "start_line": {"type": "integer"}, "end_line": {"type": "integer"}},
                ["path"],
            ),
            read_file,
        ),
        Tool(
            "search_code",
            "Regex search across files. Returns file:line: match. Use to locate symbols and call sites.",
            _obj(
                {
                    "pattern": {"type": "string"},
                    "path": path_prop,
                    "glob": {"type": "string", "description": "Filename glob, e.g. *.py"},
                    "ignore_case": {"type": "boolean"},
                },
                ["pattern"],
            ),
            search_code,
        ),
        Tool(
            "edit_file",
            "Replace exactly one occurrence of old_str with new_str. Prefer this over write_file.",
            _obj({"path": path_prop, "old_str": {"type": "string"}, "new_str": {"type": "string"}},
                 ["path", "old_str", "new_str"]),
            edit_file,
        ),
        Tool(
            "write_file",
            "Create or overwrite a file. Use for new files (e.g. a regression test).",
            _obj({"path": path_prop, "content": {"type": "string"}}, ["path", "content"]),
            write_file,
        ),
        Tool(
            "run_tests",
            f"Run the test suite (default: `{test_command}`). Pass `command` to run a subset.",
            _obj({"command": {"type": "string"}, "timeout": {"type": "integer"}}, []),
            run_tests,
        ),
        Tool(
            "run_shell",
            "Run a sandboxed shell command in the repo root (timeouts, denylist and env scrubbing apply).",
            _obj({"command": {"type": "string"}, "timeout": {"type": "integer"}}, ["command"]),
            run_shell,
        ),
        Tool(
            "repo_map",
            "Overview of all Python files with classes, function signatures and line numbers. "
            "Call this early on unfamiliar repositories.",
            _obj({}, []),
            repo_map,
        ),
        Tool("git_diff", "Show all uncommitted changes you have made so far.", _obj({}, []), git_diff),
        Tool(
            "finish",
            "Call when the task is complete and tests pass. Provide a concise summary: root cause, fix, tests.",
            _obj({"summary": {"type": "string"}}, ["summary"]),
            finish,
        ),
    ]
    return {t.name: t for t in tools}


__all__ = ["SandboxError", "Tool", "ToolError", "build_tools"]
