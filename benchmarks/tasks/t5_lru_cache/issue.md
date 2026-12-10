Cache evicts the wrong entries
Two symptoms from production: (1) an entry we read all the time still gets evicted, as if reads did not count as "use"; (2) overwriting an existing key in a full cache throws away an unrelated entry. See `lib/lru.py`.
