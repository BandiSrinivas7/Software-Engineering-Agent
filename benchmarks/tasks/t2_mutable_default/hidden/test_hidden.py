from lib.tags import add_tag


def test_explicit_list_is_extended():
    base = ["a"]
    assert add_tag("b", base) == ["a", "b"]


def test_default_not_shared_across_many_calls():
    for i in range(5):
        assert add_tag(str(i)) == [str(i)]
