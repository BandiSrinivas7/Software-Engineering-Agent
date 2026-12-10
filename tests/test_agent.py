from sweagent.agent import Agent
from sweagent.scripted import ScriptedLLM
from sweagent.tools import build_tools


def mk(ws, turns, **kw):
    return Agent(ScriptedLLM(turns), build_tools(ws), **kw)


def test_finishes(ws):
    res = mk(ws, [("ok", [("finish", {"summary": "done"})])]).run("task")
    assert res.finished and res.summary == "done" and res.stop_reason == "finished"
    assert res.usage.total == 1100


def test_unknown_tool_is_recoverable(ws):
    turns = [("", [("nope", {})]), ("", [("finish", {"summary": "ok"})])]
    assert mk(ws, turns).run("t").finished


def test_missing_arg_is_recoverable(ws):
    turns = [("", [("read_file", {})]), ("", [("finish", {"summary": "ok"})])]
    assert mk(ws, turns).run("t").finished


def test_tool_error_does_not_crash(ws):
    turns = [("", [("read_file", {"path": "../../etc/passwd"})]),
             ("", [("finish", {"summary": "ok"})])]
    agent = mk(ws, turns)
    assert agent.run("t").finished
    errors = [e for e in agent.tracer.events if e["kind"] == "tool_result" and e["is_error"]]
    assert errors


def test_max_steps(ws):
    turns = [("", [("list_dir", {})])] * 10
    res = mk(ws, turns, max_steps=3).run("t")
    assert not res.finished and res.stop_reason == "max_steps"


def test_gives_up_after_one_nudge(ws):
    res = mk(ws, [("thinking", []), ("still thinking", [])]).run("t")
    assert res.stop_reason == "no_tool_call"


def test_nudge_then_recover(ws):
    turns = [("hmm", []), ("", [("finish", {"summary": "ok"})])]
    assert mk(ws, turns).run("t").finished


def test_loop_detection_warns(ws):
    turns = [("", [("list_dir", {})])] * 3 + [("", [("finish", {"summary": "x"})])]
    agent = mk(ws, turns)
    agent.run("t")
    assert any(e["kind"] == "warning" for e in agent.tracer.events)


def test_token_budget(ws):
    turns = [("", [("list_dir", {})])] * 10
    res = mk(ws, turns, token_budget=2000).run("t")
    assert res.stop_reason == "token_budget"


def test_old_tool_results_compacted(ws):
    (ws.root / "big.txt").write_text("x" * 3000)
    turns = [("", [("read_file", {"path": "big.txt"})])] * 9 + [("", [("finish", {"summary": "ok"})])]
    seen = {}

    class Spy(ScriptedLLM):
        def complete(self, system, messages, tools):
            seen["messages"] = messages
            return super().complete(system, messages, tools)

    Agent(Spy(turns), build_tools(ws)).run("t")
    results = [b["content"] for m in seen["messages"] if isinstance(m["content"], list)
               for b in m["content"] if b.get("type") == "tool_result"]
    assert any("compacted" in r for r in results)
