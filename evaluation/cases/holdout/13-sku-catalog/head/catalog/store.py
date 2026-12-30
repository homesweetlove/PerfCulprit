"""The catalog itself."""
from catalog.skus import canonical_sku


class Article:
    __slots__ = ("sku", "name", "tiers")

    def __init__(self, sku, name, tiers):
        self.sku = sku
        self.name = name
        self.tiers = tiers


class Catalog:
    def __init__(self):
        self._articles = {}

    def __iter__(self):
        return iter(self._articles.values())

    def add(self, article):
        """Add an article or replace the one with the same SKU."""
        self._articles[article.sku] = article

    def lookup(self, code):
        """Return the article for a code typed by a customer, or None."""
        return self._articles.get(canonical_sku(code))
