"""Preflight checks before your first real-model run. `sweagent doctor --live` makes one tiny
API call to confirm credentials, tool use and token accounting actually work."""

from __future__ import annotations

import importlib.util
import os
import shutil
import sys
from dataclasses import dataclass

from .llm import LLM

FINISH_TOOL = {
    "name": "finish",
    "description": "Call this tool to finish.",
    "input_schema": {"type": "object", "properties": {"summary": {"type": "string"}},
                     "required": ["summary"]},
}


@dataclass
class Check:
    name: str
    ok: bool
    detail: str
    required: bool = True


def run_checks(live: bool = False, llm: LLM | None = None) -> list[Check]:
    checks = [
        Check("python >= 3.10", sys.version_info >= (3, 10), sys.version.split()[0]),
        Check("git on PATH", shutil.which("git") is not None, shutil.which("git") or "not found"),
        Check("pytest installed", importlib.util.find_spec("pytest") is not None,
              "needed for the default --test-cmd"),
        Check("anthropic SDK", importlib.util.find_spec("anthropic") is not None,
              "pip install 'sweagent[anthropic]'"),
        Check("ANTHROPIC_API_KEY", bool(os.environ.get("ANTHROPIC_API_KEY")), "needed for real runs"),
        Check("GITHUB_TOKEN", bool(os.environ.get("GITHUB_TOKEN")),
              "only needed for --github / --open-pr", required=False),
    ]
    if live:
        checks.append(_live_check(llm))
    return checks


def _live_check(llm: LLM | None) -> Check:
    try:
        if llm is None:
            from .llm import AnthropicLLM

            llm = AnthropicLLM()
        resp = llm.complete(
            "You are a connectivity test. Use the provided tool.",
            [{"role": "user", "content": "Call the finish tool with summary 'pong'."}],
            [FINISH_TOOL],
        )
    except Exception as exc:  # report any failure as a failed check, never crash the doctor
        return Check("live model call", False, f"{type(exc).__name__}: {str(exc)[:160]}")
    called = any(c.name == "finish" for c in resp.tool_calls)
    detail = f"tool_use ok, {resp.usage.total} tokens" if called else "model did not call the tool"
    return Check("live model call", called, detail)


def render(checks: list[Check]) -> tuple[str, bool]:
    lines = []
    for c in checks:
        mark = "ok  " if c.ok else ("FAIL" if c.required else "warn")
        lines.append(f"[{mark}] {c.name:<20} {c.detail}")
    healthy = all(c.ok for c in checks if c.required)
    lines.append("\nready for a real run" if healthy else "\nfix the FAIL items above first")
    return "\n".join(lines), healthy
