"""Configuration backed inventory."""
import copy
import json
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).with_name("rates.json")


def rates():
    """Current rates."""
    return json.loads(DATA.read_text())


def rate_for(kind):
    return rates()[kind]


class Inventory:
    margin = 1.2

    def __init__(self, items):
        self.items = items
        self.history = []

    def price(self, item):
        return item["cost"] * rate_for(item["kind"]) * self.margin

    def total(self):
        return sum(self.price(item) for item in self.items)

    def discounted(self, percent):
        out = []
        for item in self.items:
            row = dict(item)
            row["cost"] = item["cost"] * (100 - percent) / 100.0
            out.append(row)
        return out


def report(items):
    """Totals before and after the discount."""
    inventory = Inventory(items)
    cheaper = Inventory(inventory.discounted(10))
    return round(inventory.total(), 2), round(cheaper.total(), 2)
