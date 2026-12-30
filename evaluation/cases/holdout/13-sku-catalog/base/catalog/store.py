"""The catalog itself."""


class Article:
    __slots__ = ("sku", "name", "tiers")

    def __init__(self, sku, name, tiers):
        self.sku = sku
        self.name = name
        self.tiers = tiers


class Catalog:
    def __init__(self):
        self._articles = {}

    def add(self, article):
        self._articles[article.sku] = article

    def lookup(self, code):
        """Return the article for a code typed by a customer, or None."""
        return self._articles.get(code.strip().upper())
