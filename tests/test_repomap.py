from sweagent.repomap import build_repo_map
from sweagent.tools import build_tools


def test_repo_map_symbols(ws):
    (ws.root / "m.py").write_text(
        "class A:\n    def go(self, x, *a, **k):\n        pass\n\nasync def run(q, *, flag=1):\n    pass\n"
    )
    out = build_repo_map(ws.root)
    assert "m.py  (6 lines)" in out
    assert "class A  :1" in out
    assert "def go(self, x, *a, **k)  :2" in out
    assert "async def run(q, flag)  :5" in out


def test_repo_map_skips_noise_and_bad_files(ws):
    (ws.root / "__pycache__").mkdir()
    (ws.root / "__pycache__" / "x.py").write_text("def hidden(): pass\n")
    (ws.root / "bad.py").write_text("def (\n")
    out = build_repo_map(ws.root)
    assert "hidden" not in out and "bad.py  (unparseable)" in out


def test_repo_map_truncates(ws):
    for i in range(50):
        (ws.root / f"f{i}.py").write_text("def a(): pass\n" * 5)
    assert "map truncated" in build_repo_map(ws.root, max_chars=300)


def test_repo_map_is_a_tool(ws):
    (ws.root / "z.py").write_text("def zed(): pass\n")
    assert "def zed()" in build_tools(ws)["repo_map"].fn({})
