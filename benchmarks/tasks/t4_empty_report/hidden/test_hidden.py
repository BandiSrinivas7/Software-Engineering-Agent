from stats.report import summarize


def test_single_value():
    assert summarize([5]) == {"count": 1, "mean": 5}


def test_empty():
    assert summarize([]) == {"count": 0, "mean": 0.0}
