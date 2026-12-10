from lib.tags import add_tag


def test_single():
    assert add_tag("a") == ["a"]


def test_calls_are_independent():
    add_tag("x")
    assert add_tag("y") == ["y"]
