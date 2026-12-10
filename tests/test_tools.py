import pytest

from sweagent.tools import ToolError, build_tools


@pytest.fixture
def tools(ws):
    (ws.root / "a.py").write_text("x = 1\ny = 2\nx = 1\n")
    (ws.root / "b.py").write_text("def f():\n    return 41\n")
    return build_tools(ws)


def test_read_file_numbers_lines(tools):
    out = tools["read_file"].fn({"path": "b.py"})
    assert "    1  def f():" in out and "of 2 lines" in out


def test_edit_unique(tools, ws):
    tools["edit_file"].fn({"path": "b.py", "old_str": "41", "new_str": "42"})
    assert "42" in (ws.root / "b.py").read_text()


def test_edit_ambiguous_rejected(tools):
    with pytest.raises(ToolError, match="2 places"):
        tools["edit_file"].fn({"path": "a.py", "old_str": "x = 1", "new_str": "x = 3"})


def test_edit_not_found(tools):
    with pytest.raises(ToolError, match="not found"):
        tools["edit_file"].fn({"path": "b.py", "old_str": "nope", "new_str": "z"})


def test_syntax_breaking_edit_rejected_and_file_untouched(tools, ws):
    with pytest.raises(ToolError, match="not valid Python"):
        tools["edit_file"].fn({"path": "b.py", "old_str": "return 41", "new_str": "return ("})
    assert "return 41" in (ws.root / "b.py").read_text()


def test_search(tools):
    out = tools["search_code"].fn({"pattern": r"return \d+", "glob": "*.py"})
    assert "b.py:2" in out


def test_search_bad_regex(tools):
    with pytest.raises(ToolError):
        tools["search_code"].fn({"pattern": "("})


def test_write_creates_dirs(tools, ws):
    tools["write_file"].fn({"path": "pkg/new.py", "content": "z = 1\n"})
    assert (ws.root / "pkg" / "new.py").exists()


def test_list_dir_skips_noise(tools, ws):
    (ws.root / "__pycache__").mkdir()
    assert "__pycache__" not in tools["list_dir"].fn({})
