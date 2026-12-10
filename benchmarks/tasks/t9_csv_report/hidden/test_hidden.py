import pytest

from reports.format import format_report


def test_csv_multiple_rows():
    rows = [{"n": "a", "v": 1}, {"n": "b", "v": 2}]
    assert format_report(rows, "csv") == "n,v\na,1\nb,2"


def test_csv_quotes_commas():
    assert format_report([{"t": "hello, world"}], "csv") == 't\n"hello, world"'


def test_csv_escapes_quotes():
    assert format_report([{"t": 'say "hi"'}], "csv") == 't\n"say ""hi"""'


def test_csv_newline_in_field_is_quoted():
    assert format_report([{"t": "a\nb"}], "csv") == 't\n"a\nb"'


def test_empty_rows_csv():
    assert format_report([], "csv") == ""


def test_still_rejects_unknown():
    with pytest.raises(ValueError):
        format_report([{"a": 1}], "yaml")
