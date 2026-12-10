import pytest
from lib.duration import parse_duration


def test_single_unit():
    assert parse_duration("45s") == 45


def test_compound():
    assert parse_duration("1h30m") == 5400


def test_invalid():
    with pytest.raises(ValueError):
        parse_duration("soon")
