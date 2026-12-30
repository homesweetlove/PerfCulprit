"""Aggregate raw sales."""


def totals_by_product(sales):
    """Map product to revenue."""
    totals = {}
    for product, count, price in sales:
        totals[product] = totals.get(product, 0) + count * price
    return totals


def grand_total(totals):
    result = 0
    for product in totals:
        result += totals[product]
    return result
