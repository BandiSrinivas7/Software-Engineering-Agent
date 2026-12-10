from lib.lru import LRUCache


def test_updating_existing_key_when_full_does_not_evict():
    c = LRUCache(2)
    c.put("a", 1)
    c.put("b", 2)
    c.put("b", 20)
    assert len(c) == 2 and c.get("a") == 1 and c.get("b") == 20


def test_update_refreshes_recency():
    c = LRUCache(4)
    for k, v in (("a", 1), ("b", 2), ("c", 3)):
        c.put(k, v)
    c.put("a", 10)  # a becomes most recently used
    c.put("d", 4)
    c.put("e", 5)  # cache full: oldest is now b, not a
    assert c.get("b") is None and c.get("a") == 10


def test_capacity_one():
    c = LRUCache(1)
    c.put("a", 1)
    c.put("b", 2)
    assert c.get("a") is None and c.get("b") == 2
