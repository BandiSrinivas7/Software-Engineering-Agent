"""Structured tracing: every model call and tool call is recorded as a JSONL event.

Traces make agent behaviour auditable and debuggable, and power the run report.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any


class Tracer:
    def __init__(self, path: Path | None = None, verbose: bool = False) -> None:
        self.path = Path(path) if path else None
        self.verbose = verbose
        self.events: list[dict[str, Any]] = []
        self._t0 = time.time()
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text("")

    def emit(self, kind: str, **data: Any) -> None:
        event = {"t": round(time.time() - self._t0, 3), "kind": kind, **data}
        self.events.append(event)
        if self.path:
            with self.path.open("a") as fh:
                fh.write(json.dumps(event, default=str) + "\n")
        if self.verbose:
            self._print(event)

    @staticmethod
    def _print(event: dict[str, Any]) -> None:
        kind = event["kind"]
        if kind == "tool_call":
            args = json.dumps(event["input"], default=str)
            print(f"  \033[36m→ {event['name']}\033[0m {args[:140]}", file=sys.stderr)
        elif kind == "tool_result":
            flag = "\033[31m✗\033[0m" if event.get("is_error") else "\033[32m✓\033[0m"
            first = event["output"].strip().splitlines()[:1]
            print(f"    {flag} {first[0][:120] if first else ''}", file=sys.stderr)
        elif kind == "assistant_text" and event["text"].strip():
            print(f"\033[2m  {event['text'].strip()[:200]}\033[0m", file=sys.stderr)
        elif kind in ("stage", "warning"):
            print(f"\033[1m[{kind}] {event.get('message', '')}\033[0m", file=sys.stderr)

    def tool_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for e in self.events:
            if e["kind"] == "tool_call":
                counts[e["name"]] = counts.get(e["name"], 0) + 1
        return counts
