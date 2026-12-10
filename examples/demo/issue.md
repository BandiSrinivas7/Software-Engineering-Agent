apply_discount returns negative prices
When I apply a 20% discount to a 100.00 item I expect 80.00, but checkout shows -100.00.
Steps: `apply_discount(100, 20)`. Expected 80, got -100.
