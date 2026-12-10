from datetime import date

from lib.bizdays import business_days


def test_week_plus_monday():
    assert business_days(date(2026, 12, 7), date(2026, 12, 14)) == 6


def test_weekend_only_is_zero():
    assert business_days(date(2026, 12, 12), date(2026, 12, 13)) == 0


def test_single_weekday_is_one():
    assert business_days(date(2026, 12, 9), date(2026, 12, 9)) == 1


def test_single_weekend_day_is_zero():
    assert business_days(date(2026, 12, 12), date(2026, 12, 12)) == 0


def test_end_before_start_is_zero():
    assert business_days(date(2026, 12, 11), date(2026, 12, 7)) == 0


def test_spans_two_weeks():
    assert business_days(date(2026, 12, 9), date(2026, 12, 22)) == 10
