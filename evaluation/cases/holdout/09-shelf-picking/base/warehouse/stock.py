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


def places_for(records, article):
    """Records of one article, the fullest shelf first."""
    found = [record for record in records if record.article == article]
    found.sort(key=lambda record: (-record.count, record.aisle, record.bay))
    return found
