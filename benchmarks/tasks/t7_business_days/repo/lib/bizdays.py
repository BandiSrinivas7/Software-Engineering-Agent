from datetime import date, timedelta


def business_days(start: date, end: date) -> int:
    """Count weekdays (Mon-Fri) from start to end, both inclusive."""
    count = 0
    day = start
    while day < end:
        if day.weekday() > 5:
            count += 1
        day += timedelta(days=1)
    return count
