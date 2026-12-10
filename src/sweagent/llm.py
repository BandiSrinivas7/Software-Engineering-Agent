"""Provider-agnostic LLM interface plus an Anthropic implementation.

The agent only depends on `LLM.complete`, so providers (and test doubles) are swappable.
Messages use Anthropic-style content blocks:
    {"role": "assistant", "content": [{"type": "text"|"tool_use", ...}]}
    {"role": "user", "content": [{"type": "tool_result", "tool_use_id": ..., "content": ...}]}
"""

from __future__ import annotations

import os
import random
import time
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0

    def add(self, other: Usage) -> None:
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        self.cache_read_tokens += other.cache_read_tokens

    @property
    def total(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass
class LLMResponse:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    stop_reason: str = "end_turn"
    usage: Usage = field(default_factory=Usage)

    def to_blocks(self) -> list[dict[str, Any]]:
        blocks: list[dict[str, Any]] = []
        if self.text:
            blocks.append({"type": "text", "text": self.text})
        for call in self.tool_calls:
            blocks.append(
                {"type": "tool_use", "id": call.id, "name": call.name, "input": call.input}
            )
        return blocks or [{"type": "text", "text": "(no output)"}]


class LLM(Protocol):
    def complete(
        self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> LLMResponse: ...


class LLMError(RuntimeError):
    pass


class AnthropicLLM:
    """Claude via the official SDK, with retries/backoff and prompt caching."""

    def __init__(
        self,
        model: str | None = None,
        max_tokens: int = 4096,
        max_retries: int = 5,
        api_key: str | None = None,
    ) -> None:
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover
            raise LLMError("Install the SDK: pip install 'sweagent[anthropic]'") from exc
        key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise LLMError("ANTHROPIC_API_KEY is not set")
        self._anthropic = anthropic
        self.client = anthropic.Anthropic(api_key=key)
        self.model = model or os.environ.get("SWE_AGENT_MODEL", "claude-sonnet-4-5")
        self.max_tokens = max_tokens
        self.max_retries = max_retries

    def complete(
        self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> LLMResponse:
        # Cache the stable prefix (system prompt + tool schemas) across turns.
        cached_tools = [dict(t) for t in tools]
        if cached_tools:
            cached_tools[-1]["cache_control"] = {"type": "ephemeral"}
        system_blocks = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]

        retryable = (
            self._anthropic.RateLimitError,
            self._anthropic.APIConnectionError,
            self._anthropic.InternalServerError,
        )
        for attempt in range(self.max_retries + 1):
            try:
                resp = self.client.messages.create(
                    model=self.model,
                    max_tokens=self.max_tokens,
                    system=system_blocks,
                    tools=cached_tools,
                    messages=messages,
                )
                return self._parse(resp)
            except retryable as exc:
                if attempt == self.max_retries:
                    raise LLMError(f"LLM call failed after retries: {exc}") from exc
                time.sleep(min(30, 2**attempt) + random.random())
        raise LLMError("unreachable")  # pragma: no cover

    @staticmethod
    def _parse(resp: Any) -> LLMResponse:
        text_parts: list[str] = []
        calls: list[ToolCall] = []
        for block in resp.content:
            if block.type == "text":
                text_parts.append(block.text)
            elif block.type == "tool_use":
                calls.append(ToolCall(id=block.id, name=block.name, input=dict(block.input)))
        u = resp.usage
        usage = Usage(
            input_tokens=getattr(u, "input_tokens", 0) or 0,
            output_tokens=getattr(u, "output_tokens", 0) or 0,
            cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
        )
        return LLMResponse("\n".join(text_parts), calls, resp.stop_reason or "end_turn", usage)
