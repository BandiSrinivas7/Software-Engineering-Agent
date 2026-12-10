from datetime import date

from lib.bizdays import business_days


def test_full_work_week():
    assert business_days(date(2026, 12, 7), date(2026, 12, 11)) == 5
