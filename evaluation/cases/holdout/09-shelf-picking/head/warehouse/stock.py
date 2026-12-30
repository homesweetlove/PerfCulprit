"""Stock records."""


class StockRecord:
    __slots__ = ("article", "aisle", "bay", "count")

    def __init__(self, article, aisle, bay, count):
        self.article = article
        self.aisle = aisle
        self.bay = bay
        self.count = count

    def place(self):
        return f"{self.aisle}{self.bay:02d}"


def _fullest_first(record):
    return (-record.count, record.aisle, record.bay)


def index_by_article(records):
    """Map each article to its records, the fullest shelf first."""
    index = {}
    for record in records:
        index.setdefault(record.article, []).append(record)
    for found in index.values():
        found.sort(key=_fullest_first)
    return index
