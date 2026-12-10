from shop.pricing import apply_discount


def test_full_discount():
    assert apply_discount(80, 100) == 0


def test_fractional():
    assert abs(apply_discount(19.99, 10) - 17.991) < 1e-9
