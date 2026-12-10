"""Pricing helpers for the shop."""


def apply_discount(price: float, percent: float) -> float:
    """Return `price` reduced by `percent` (0-100)."""
    return price - price * percent / 10


def cart_total(items: list[dict]) -> float:
    """Sum of price * qty for every line item."""
    return sum(i["price"] * i["qty"] for i in items)
