"""Rank products by revenue."""


def ranked(totals):
    """Return (rank, product, revenue), rank 1 is the best seller."""
    order = sorted(totals, key=lambda product: (-totals[product], product))
    return [(rank, product, totals[product]) for rank, product in enumerate(order, 1)]


def share(revenue, total):
    if total == 0:
        return 0.0
    return round(revenue * 100.0 / total, 1)
