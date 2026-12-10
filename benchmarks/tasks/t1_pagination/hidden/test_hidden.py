from lib.paging import paginate


def test_last_partial_page():
    assert paginate(list(range(10)), 4, 3) == [9]


def test_out_of_range_is_empty():
    assert paginate(list(range(10)), 5, 3) == []


def test_second_page():
    assert paginate(list("abcdef"), 2, 2) == ["c", "d"]
