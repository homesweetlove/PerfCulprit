"""Text layout of the report."""
from sales.ranking import ranked, share
from sales.summary import grand_total, totals_by_product


WIDTH = 41


def rule(width=WIDTH):
    """Horizontal line."""
    return "-" * width


def report(sales):
    """Return the lines of the report for (product, count, price) sales."""
    totals = totals_by_product(sales)
    total = grand_total(totals)
    lines = [f"{'#':>4} {'product':<16}{'revenue':>12}{'share':>8}", rule()]
    for rank, product, revenue in ranked(totals):
        lines.append(f"{rank:>4} {product:<16}{revenue:>12}{share(revenue, total):>7}%")
    lines.append(rule())
    lines.append(f"{'total':<21}{total:>12}")
    return lines
