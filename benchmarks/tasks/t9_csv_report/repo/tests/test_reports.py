import pytest

from reports.format import format_report


def test_text_format_unchanged():
    assert format_report([{"a": 1, "b": "x"}]) == "a=1, b=x"


def test_unknown_format():
    with pytest.raises(ValueError):
        format_report([{"a": 1}], "xml")


def test_csv_basic():
    assert format_report([{"a": 1, "b": "x"}], "csv") == "a,b\n1,x"
