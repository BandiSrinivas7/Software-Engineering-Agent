"""Repo map: a compact symbol index (classes, functions, signatures, line numbers).

Gives the agent a whole-repo overview in one cheap call instead of many read_file calls,
which matters on larger codebases. Built from the stdlib `ast` module (Python files).
A tree-sitter backend would extend this to other languages.
"""

from __future__ import annotations

import ast
from pathlib import Path

SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", ".pytest_cache", "build", "dist"}


def _sig(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    args = [a.arg for a in node.args.posonlyargs + node.args.args]
    if node.args.vararg:
        args.append("*" + node.args.vararg.arg)
    args += [a.arg for a in node.args.kwonlyargs]
    if node.args.kwarg:
        args.append("**" + node.args.kwarg.arg)
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    return f"{prefix} {node.name}({', '.join(args)})"


def _symbols(tree: ast.Module) -> list[str]:
    lines: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            lines.append(f"  class {node.name}  :{node.lineno}")
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    lines.append(f"    {_sig(child)}  :{child.lineno}")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            lines.append(f"  {_sig(node)}  :{node.lineno}")
    return lines


def build_repo_map(root: Path, max_chars: int = 6000) -> str:
    out: list[str] = []
    size = 0
    py_files = [
        p for p in sorted(root.rglob("*.py"))
        if not any(part in SKIP_DIRS for part in p.relative_to(root).parts)
    ]
    for path in py_files:
        rel = path.relative_to(root)
        try:
            source = path.read_text()
            tree = ast.parse(source)
        except (SyntaxError, UnicodeDecodeError):
            block = [f"{rel}  (unparseable)"]
        else:
            block = [f"{rel}  ({len(source.splitlines())} lines)", *_symbols(tree)]
        text = "\n".join(block)
        if size + len(text) > max_chars:
            out.append(f"[map truncated: {len(py_files)} python files total; use search_code]")
            break
        out.append(text)
        size += len(text) + 1
    return "\n".join(out) or "(no python files found)"
