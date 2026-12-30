"""Tax rates in basis points."""

RATES_BP = {"standard": 2000, "reduced": 700, "zero": 0}


def tax_cents(net, code):
    return (net * RATES_BP[code] + 5000) // 10000


def known_codes():
    """Return every configured tax code in alphabetical order."""
    return sorted(RATES_BP)


def check_code(code):
    """Raise ValueError for a tax code without a configured rate."""
    if code not in RATES_BP:
        raise ValueError(f"unknown tax code {code!r}, expected one of {known_codes()}")
