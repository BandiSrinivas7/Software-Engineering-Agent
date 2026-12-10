"""The agent loop: model -> tool calls -> observations -> model, with guardrails.

Guardrails:
  * hard step limit and token budget
  * repeated-action (loop) detection with a corrective nudge
  * old tool outputs are compacted so context stays bounded on long runs
  * tool exceptions become observations, never crashes
  * a model that stops without calling `finish` gets one nudge before we give up
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from .llm import LLM, Usage
from .prompts import SYSTEM_PROMPT
from .sandbox import SandboxError, truncate
from .tools import Tool, ToolError
from .trace import Tracer

KEEP_FULL_RESULTS = 6  # most recent tool results kept verbatim
COMPACT_TO = 400


@dataclass
class AgentResult:
    finished: bool
    summary: str
    steps: int
    stop_reason: str  # finished | max_steps | token_budget | no_tool_call | error
    usage: Usage = field(default_factory=Usage)


class Agent:
    def __init__(
        self,
        llm: LLM,
        tools: dict[str, Tool],
        tracer: Tracer | None = None,
        max_steps: int = 30,
        token_budget: int = 600_000,
        system_prompt: str = SYSTEM_PROMPT,
    ) -> None:
        self.llm = llm
        self.tools = tools
        self.tracer = tracer or Tracer()
        self.max_steps = max_steps
        self.token_budget = token_budget
        self.system_prompt = system_prompt

    # ------------------------------------------------------------------ public
    def run(self, task_prompt: str) -> AgentResult:
        messages: list[dict[str, Any]] = [{"role": "user", "content": task_prompt}]
        specs = [t.spec() for t in self.tools.values()]
        usage = Usage()
        recent_calls: list[str] = []
        nudged = False

        for step in range(1, self.max_steps + 1):
            if usage.total >= self.token_budget:
                return self._end(False, "token budget exhausted", step - 1, "token_budget", usage)

            self._compact(messages)
            response = self.llm.complete(self.system_prompt, messages, specs)
            usage.add(response.usage)
            self.tracer.emit(
                "model_call", step=step, stop_reason=response.stop_reason,
                input_tokens=response.usage.input_tokens, output_tokens=response.usage.output_tokens,
            )
            if response.text:
                self.tracer.emit("assistant_text", step=step, text=response.text)
            messages.append({"role": "assistant", "content": response.to_blocks()})

            if not response.tool_calls:
                if nudged:
                    return self._end(False, response.text, step, "no_tool_call", usage)
                nudged = True
                messages.append({
                    "role": "user",
                    "content": "You must keep using tools. If the work is done and tests pass, call `finish`.",
                })
                continue

            results: list[dict[str, Any]] = []
            finished_summary: str | None = None
            for call in response.tool_calls:
                self.tracer.emit("tool_call", step=step, name=call.name, input=call.input)
                output, is_error = self._execute(call.name, call.input)
                self.tracer.emit("tool_result", step=step, name=call.name, output=output[:2000],
                                 is_error=is_error)
                if call.name == "finish" and not is_error:
                    finished_summary = output
                results.append({
                    "type": "tool_result", "tool_use_id": call.id, "content": output,
                    **({"is_error": True} if is_error else {}),
                })

            messages.append({"role": "user", "content": results})
            if finished_summary is not None:
                return self._end(True, finished_summary, step, "finished", usage)

            # loop detection: identical call 3x in a row
            sig = json.dumps([(c.name, c.input) for c in response.tool_calls], sort_keys=True)
            recent_calls.append(sig)
            if len(recent_calls) >= 3 and len(set(recent_calls[-3:])) == 1:
                self.tracer.emit("warning", message="repeated identical action detected")
                messages.append({
                    "role": "user",
                    "content": "You repeated the same action 3 times with no progress. "
                               "Step back, re-read the error, and try a different approach.",
                })
                recent_calls.clear()

        return self._end(False, "step limit reached", self.max_steps, "max_steps", usage)

    # ---------------------------------------------------------------- internals
    def _execute(self, name: str, args: dict[str, Any]) -> tuple[str, bool]:
        tool = self.tools.get(name)
        if tool is None:
            return f"unknown tool '{name}'. Available: {', '.join(self.tools)}", True
        missing = [k for k in tool.schema.get("required", []) if k not in args]
        if missing:
            return f"missing required argument(s): {', '.join(missing)}", True
        try:
            return truncate(tool.fn(args)), False
        except (ToolError, SandboxError) as exc:
            return f"ERROR: {exc}", True
        except Exception as exc:  # tool bugs must not kill the run
            return f"ERROR: unexpected {type(exc).__name__}: {exc}", True

    @staticmethod
    def _compact(messages: list[dict[str, Any]]) -> None:
        """Shrink old tool results in place to keep the context window bounded."""
        seen = 0
        for msg in reversed(messages):
            if msg["role"] != "user" or not isinstance(msg["content"], list):
                continue
            for block in msg["content"]:
                if block.get("type") == "tool_result":
                    seen += 1
                    content = block["content"]
                    if seen > KEEP_FULL_RESULTS and isinstance(content, str) and len(content) > COMPACT_TO:
                        block["content"] = content[:COMPACT_TO] + "\n...[older output compacted]"

    def _end(self, ok: bool, summary: str, steps: int, reason: str, usage: Usage) -> AgentResult:
        self.tracer.emit("agent_end", finished=ok, stop_reason=reason, steps=steps,
                         total_tokens=usage.total)
        return AgentResult(ok, summary, steps, reason, usage)
