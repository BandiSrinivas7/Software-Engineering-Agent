from shop.pricing import apply_discount, cart_total


def test_apply_discount_basic():
    assert apply_discount(100, 20) == 80


def test_apply_discount_zero():
    assert apply_discount(50, 0) == 50


def test_cart_total():
    assert cart_total([{"price": 2.0, "qty": 3}, {"price": 1.5, "qty": 2}]) == 9.0
