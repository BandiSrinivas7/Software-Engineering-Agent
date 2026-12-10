from conf.loader import DEFAULTS, load
from conf.merge import merge


def test_file_beats_defaults():
    assert load({"debug": True}, {})["debug"] is True


def test_nested_override_keeps_sibling_keys():
    cfg = load({"db": {"host": "db.internal"}}, {})
    assert cfg["db"] == {"host": "db.internal", "port": 5432}


def test_three_layers():
    cfg = load({"db": {"host": "file-host", "port": 1}}, {"db": {"port": 2}})
    assert cfg["db"] == {"host": "file-host", "port": 2}


def test_defaults_are_never_mutated():
    cfg = load({}, {})
    cfg["db"]["host"] = "mutated"
    assert DEFAULTS["db"]["host"] == "localhost"


def test_merge_does_not_mutate_inputs():
    a, b = {"x": {"y": 1}}, {"x": {"z": 2}}
    out = merge(a, b)
    out["x"]["y"] = 99
    assert a == {"x": {"y": 1}} and b == {"x": {"z": 2}}
