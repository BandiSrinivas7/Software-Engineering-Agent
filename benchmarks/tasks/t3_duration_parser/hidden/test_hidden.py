import pytest
from lib.duration import parse_duration


def test_three_units():
    assert parse_duration("1h2m3s") == 3723


def test_trailing_garbage_rejected():
    with pytest.raises(ValueError):
        parse_duration("1h30x")


def test_empty_rejected():
    with pytest.raises(ValueError):
        parse_duration("")
