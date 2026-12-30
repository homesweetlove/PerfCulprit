import random

from sales.layout import report


def setup_sales_report():
    rng = random.Random(101)
    return [
        (f"product-{rng.randrange(400):03d}", rng.randint(1, 9), rng.randint(100, 9900))
        for _ in range(1500)
    ]


def bench_sales_report(sales):
    return report(sales)
