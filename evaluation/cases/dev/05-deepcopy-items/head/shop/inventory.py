"""Configuration backed inventory."""
import copy
import json
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).with_name("rates.json")


@lru_cache(maxsize=4)
def rates():
    return json.loads(DATA.read_text())


def rate_for(kind):
    return rates()[kind]


class Inventory:
    margin = 1.20

    def __init__(self, items):
        self.items = items
        self.history = []

    def price(self, item):
        return item["cost"] * rate_for(item["kind"]) * self.margin

    def total(self) -> float:
        """Sum of prices."""
        return sum(self.price(item) for item in self.items)

    def discounted(self, percent):
        out = []
        for item in self.items:
            row = copy.deepcopy(item)
            row["cost"] = item["cost"] * (100 - percent) / 100
            out.append(row)
        return out


def report(items):
    inventory = Inventory(items)
    cheaper = Inventory(inventory.discounted(10))
    return round(inventory.total(), 2), round(cheaper.total(), 2)
