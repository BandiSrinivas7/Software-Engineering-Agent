"""Deterministic LLM doubles. They let the whole pipeline run offline in CI, demos and evals.

ScriptedLLM replays a fixed list of turns. `oracle_llm` builds a "perfect engineer" script from a
known-good patch, which is used to (a) demo the system without an API key, (b) prove each
benchmark task is solvable and the harness is sound, and (c) test the orchestrator end to end.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .llm import LLMResponse, ToolCall, Usage

Turn = tuple[str, list[tuple[str, dict[str, Any]]]]


class ScriptedLLM:
    def __init__(self, turns: list[Turn]) -> None:
        self.turns = list(turns)
        self.calls = 0

    def complete(self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]):
        if self.calls >= len(self.turns):
            return LLMResponse(text="(script exhausted)", stop_reason="end_turn")
        text, calls = self.turns[self.calls]
        self.calls += 1
        tool_calls = [ToolCall(f"toolu_{self.calls}_{i}", n, a) for i, (n, a) in enumerate(calls)]
        return LLMResponse(
            text=text,
            tool_calls=tool_calls,
            stop_reason="tool_use" if tool_calls else "end_turn",
            usage=Usage(input_tokens=1000, output_tokens=100),
        )


def oracle_turns(oracle: dict[str, Any]) -> list[Turn]:
    turns: list[Turn] = [
        ("Let me look at the repository layout.", [("list_dir", {"path": ".", "depth": 3})]),
        ("Reproduce the failure first.", [("run_tests", {})]),
    ]
    for edit in oracle["edits"]:
        turns.append((f"Inspecting {edit['path']}.", [("read_file", {"path": edit["path"]})]))
        if "content" in edit:
            turns.append(("Adding a new file.", [("write_file", edit)]))
        else:
            turns.append(("Applying the fix.", [("edit_file", edit)]))
    turns.append(("Re-run the suite to verify.", [("run_tests", {})]))
    turns.append(("Done.", [("finish", {"summary": oracle["summary"]})]))
    return turns


def oracle_llm(oracle_path: str | Path) -> ScriptedLLM:
    return ScriptedLLM(oracle_turns(json.loads(Path(oracle_path).read_text())))
