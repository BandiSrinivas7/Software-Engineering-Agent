parse_duration ignores everything after the first unit
`parse_duration("1h30m")` returns 3600 but should return 5400. Compound durations are silently truncated. Invalid input should still raise ValueError.
