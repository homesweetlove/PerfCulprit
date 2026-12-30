"""Rank products by revenue."""


def ranked(totals):
    """Return (rank, product, revenue), rank 1 is the best seller."""
    order = sorted(totals, key=lambda product: (-totals[product], product))
    rows = [(order.index(product) + 1, product, revenue) for product, revenue in totals.items()]
    rows.sort()
    return rows


def share(revenue, total):
    """Percentage of the total with one decimal."""
    return round(revenue * 100.0 / total, 1) if total else 0.0
