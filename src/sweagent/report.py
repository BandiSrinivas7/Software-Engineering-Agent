from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .workflow import SolveReport


def render_markdown(r: SolveReport, issue_title: str, issue_body: str) -> str:
    status = "✅ VERIFIED" if r.verified else "❌ NOT VERIFIED"
    tools = ", ".join(f"{k}×{v}" for k, v in sorted(r.tool_counts.items())) or "-"
    problems = "\n".join(f"- {p}" for p in r.problems) or "- none"
    files = "\n".join(f"- `{f}`" for f in r.files_changed) or "- none"
    return f"""# Run report: {issue_title or 'untitled issue'}

**Status:** {status}
**Agent stop reason:** `{r.agent.stop_reason}` after {r.agent.steps} steps
**Tokens:** {r.agent.usage.total:,} (in {r.agent.usage.input_tokens:,} / out {r.agent.usage.output_tokens:,})
**Duration:** {r.duration_s:.1f}s
**Tests before:** {'pass' if r.baseline_ok else 'FAIL'}  |  **Tests after:** {'pass' if r.final_ok else 'FAIL'}

## Issue
{issue_body.strip()}

## Agent summary
{r.agent.summary.strip() or '(none)'}

## Verification problems
{problems}

## Files changed
{files}

## Tool usage
{tools}

## Patch
```diff
{r.patch.strip() or '(empty)'}
```
"""
