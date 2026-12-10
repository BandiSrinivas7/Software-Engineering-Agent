from sweagent.doctor import render, run_checks
from sweagent.scripted import ScriptedLLM


def test_missing_key_is_reported(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    checks = {c.name: c for c in run_checks()}
    assert not checks["ANTHROPIC_API_KEY"].ok
    text, healthy = render(list(checks.values()))
    assert "FAIL" in text and not healthy


def test_github_token_is_optional(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    checks = {c.name: c for c in run_checks()}
    assert not checks["GITHUB_TOKEN"].ok and not checks["GITHUB_TOKEN"].required


def test_live_check_passes_when_model_calls_tool():
    llm = ScriptedLLM([("", [("finish", {"summary": "pong"})])])
    live = next(c for c in run_checks(live=True, llm=llm) if c.name == "live model call")
    assert live.ok and "tool_use ok" in live.detail


def test_live_check_fails_when_model_ignores_tool():
    checks = run_checks(live=True, llm=ScriptedLLM([("hello", [])]))
    live = next(c for c in checks if c.name == "live model call")
    assert not live.ok


def test_live_check_never_raises():
    class Broken:
        def complete(self, *a):
            raise RuntimeError("401 invalid x-api-key")

    live = next(c for c in run_checks(live=True, llm=Broken()) if c.name == "live model call")
    assert not live.ok and "401" in live.detail
