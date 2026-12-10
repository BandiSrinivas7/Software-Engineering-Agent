from billing.invoice import invoice_total


def test_classic_float_trap():
    assert invoice_total([(1.005, 1)]) == 1.01


def test_tax_half_cent_rounds_up():
    assert invoice_total([(10.0, 1)], tax_rate=0.0825) == 10.83


def test_accumulated_float_error():
    assert invoice_total([(0.1, 3)]) == 0.3


def test_many_lines():
    assert invoice_total([(0.1, 1)] * 10) == 1.0


def test_zero_lines():
    assert invoice_total([]) == 0.0
