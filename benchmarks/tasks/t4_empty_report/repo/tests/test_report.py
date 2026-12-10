from stats.report import summarize


def test_summary():
    assert summarize([1, 2, 3]) == {"count": 3, "mean": 2}


def test_empty_dataset_does_not_crash():
    assert summarize([]) == {"count": 0, "mean": 0.0}
