"""Static HTML dashboard over past runs (no server, no JS): outcomes, tokens, tool timelines."""

from __future__ import annotations

import json
from html import escape
from pathlib import Path

CSS = """
:root{--bg:#fafaf9;--fg:#1c1917;--mut:#78716c;--card:#fff;--line:#e7e5e4;--ok:#15803d;--bad:#b91c1c}
@media (prefers-color-scheme:dark){:root{--bg:#1c1917;--fg:#fafaf9;--mut:#a8a29e;--card:#292524;--line:#44403c;--ok:#4ade80;--bad:#f87171}}
body{margin:0;padding:24px 16px;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,sans-serif}
main{max-width:960px;margin:0 auto}h1{font-size:22px;margin:0 0 4px}.sub{color:var(--mut);margin-bottom:20px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:24px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.card b{display:block;font-size:24px}.card span{color:var(--mut);font-size:13px}
details{background:var(--card);border:1px solid var(--line);border-radius:10px;margin-bottom:10px;padding:10px 14px}
summary{cursor:pointer;display:flex;gap:10px;align-items:baseline;flex-wrap:wrap}
.ok{color:var(--ok);font-weight:600}.bad{color:var(--bad);font-weight:600}.mut{color:var(--mut);font-size:13px}
pre{overflow:auto;background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:10px;font-size:12.5px}
ol{padding-left:20px;margin:8px 0}
"""


def _load_run(run: Path) -> dict | None:
    result = run / "result.json"
    if not result.exists():
        return None
    data = json.loads(result.read_text())
    report = run / "report.md"
    title = report.read_text().splitlines()[0].replace("# Run report:", "").strip() if report.exists() else run.name
    steps = []
    trace = run / "trace.jsonl"
    if trace.exists():
        for line in trace.read_text().splitlines():
            ev = json.loads(line)
            if ev["kind"] == "tool_call":
                steps.append((ev["name"], json.dumps(ev["input"])[:110]))
    patch = (run / "patch.diff").read_text() if (run / "patch.diff").exists() else ""
    return {**data, "title": title, "name": run.name, "timeline": steps, "patch": patch}


def build_dashboard(runs_dir: Path) -> str:
    runs = [r for p in sorted(Path(runs_dir).iterdir(), reverse=True) if p.is_dir()
            if (r := _load_run(p))]
    n = len(runs)
    ok = sum(r["verified"] for r in runs)
    tokens = sum(r["tokens"] for r in runs)
    avg_steps = sum(r["steps"] for r in runs) / n if n else 0
    cards = [
        ("Runs", str(n)),
        ("Verified", f"{ok}/{n}" + (f" ({100 * ok // n}%)" if n else "")),
        ("Avg steps", f"{avg_steps:.1f}"),
        ("Total tokens", f"{tokens:,}"),
    ]
    cards_html = "".join(f'<div class="card"><b>{escape(v)}</b><span>{escape(k)}</span></div>' for k, v in cards)
    items = []
    for r in runs:
        status = '<span class="ok">verified</span>' if r["verified"] else '<span class="bad">not verified</span>'
        timeline = "".join(f"<li><code>{escape(n_)}</code> <span class='mut'>{escape(a)}</span></li>"
                           for n_, a in r["timeline"])
        problems = "".join(f"<li>{escape(p)}</li>" for p in r["problems"])
        items.append(
            f"<details><summary>{status}<strong>{escape(r['title'])}</strong>"
            f"<span class='mut'>{r['steps']} steps · {r['tokens']:,} tokens · {r['duration_s']}s · "
            f"{escape(r['stop_reason'])}</span></summary>"
            f"{f'<p class=bad>Problems</p><ul>{problems}</ul>' if problems else ''}"
            f"<p class='mut'>Tool timeline</p><ol>{timeline}</ol>"
            f"<p class='mut'>Patch</p><pre>{escape(r['patch'] or '(empty)')}</pre></details>"
        )
    plural = "" if n == 1 else "s"
    body = "".join(items) or "<p class='mut'>No runs found.</p>"
    return (
        f"<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        f"<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>sweagent runs</title><style>{CSS}</style></head><body><main>"
        f"<h1>sweagent run dashboard</h1><div class='sub'>{n} run{plural} from {escape(str(runs_dir))}</div>"
        f"<div class='cards'>{cards_html}</div>{body}</main></body></html>"
    )
