import random

from catalog.pricing import format_total, price_basket
from catalog.skus import make_sku
from catalog.store import Article, Catalog


def _catalog(count):
    rng = random.Random(8)
    catalog = Catalog()
    skus = []
    for number in range(count):
        sku = make_sku(rng.choice(["LMP", "DSK", "CHR"]), number)
        price = rng.randint(200, 90000)
        catalog.add(Article(sku, f"Article {number}", [(1, price), (10, price * 9 // 10), (50, price * 4 // 5)]))
        skus.append(sku)
    return catalog, skus


CATALOG, SKUS = _catalog(3000)


def setup_sku_catalog():
    rng = random.Random(9)
    basket = []
    for _ in range(4000):
        code = rng.choice(SKUS)
        style = rng.randrange(4)
        if style == 0:
            code = code.lower()
        elif style == 1:
            code = f" {code} "
        elif style == 2 and rng.random() < 0.05:
            code = "XXX-000000-0"
        basket.append((code, rng.randint(1, 80)))
    return basket


def bench_sku_catalog(basket):
    total, unknown = price_basket(CATALOG, basket)
    return format_total(total), len(unknown)
