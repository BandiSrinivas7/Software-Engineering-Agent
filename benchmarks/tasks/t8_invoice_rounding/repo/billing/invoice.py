def line_total(price: float, qty: int) -> float:
    return price * qty


def invoice_total(lines: list[tuple[float, int]], tax_rate: float = 0.0) -> float:
    """Total including tax, in currency units rounded to cents."""
    subtotal = sum(line_total(p, q) for p, q in lines)
    return round(subtotal * (1 + tax_rate), 2)
