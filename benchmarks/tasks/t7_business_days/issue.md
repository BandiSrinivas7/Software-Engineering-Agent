Business day counter returns nonsense
`business_days(Mon 7 Dec 2026, Fri 11 Dec 2026)` should be 5 (inclusive of both ends) but returns 0. Other ranges look wrong too: it seems to be counting the wrong days. Please check the whole function, not just this example.
