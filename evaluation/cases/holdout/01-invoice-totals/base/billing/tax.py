"""Tax rates in basis points."""

RATES_BP = {"standard": 2000, "reduced": 700, "zero": 0}


def tax_cents(net, code):
    return (net * RATES_BP[code] + 5000) // 10000


def known_codes():
    codes = []
    for code in RATES_BP:
        codes.append(code)
    codes.sort()
    return codes
