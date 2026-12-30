import random

from warehouse.picking import plan
from warehouse.sheet import sheet
from warehouse.stock import StockRecord


def _stock(count):
    rng = random.Random(3)
    return [
        StockRecord(f"A{rng.randrange(400):04d}", rng.choice("ABCDEF"), rng.randrange(60), rng.randint(0, 12))
        for _ in range(count)
    ]


def _order(count):
    rng = random.Random(4)
    return [(f"A{rng.randrange(420):04d}", rng.randint(1, 20)) for _ in range(count)]


STOCK = _stock(1500)
ORDER = _order(250)


def bench_shelf_picking():
    picks, missing = plan(STOCK, ORDER)
    return len(picks), sheet(picks, missing)
