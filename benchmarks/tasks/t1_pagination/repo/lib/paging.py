def paginate(items: list, page: int, per_page: int) -> list:
    """Return the items on a 1-indexed `page`."""
    start = page * per_page
    return items[start:start + per_page]


def page_count(total: int, per_page: int) -> int:
    return (total + per_page - 1) // per_page
