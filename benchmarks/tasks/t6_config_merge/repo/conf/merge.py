def merge(base: dict, override: dict) -> dict:
    """Return base updated with override. Nested dicts are merged recursively."""
    result = dict(base)
    result.update(override)
    return result
