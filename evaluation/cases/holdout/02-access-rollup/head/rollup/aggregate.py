"""Group parsed hits by hour and section."""


class Bucket:
    __slots__ = ("hits", "errors", "size", "clients")

    def __init__(self):
        self.hits = 0
        self.errors = 0
        self.size = 0
        self.clients = set()

    def add(self, hit):
        self.hits += 1
        self.size += hit.size
        if hit.status >= 500:
            self.errors += 1
        self.clients.add(hit.client)


def section(path: str) -> str:
    """First path segment, or ``root`` for the front page."""
    parts = path.split("/", 2)
    return parts[1] or "root"


def aggregate(hits) -> dict[tuple[str, str], Bucket]:
    """Collect hits into one bucket per hour and section."""
    buckets = {}
    for hit in hits:
        key = (hit.hour, section(hit.path))
        if key not in buckets:
            buckets[key] = Bucket()
        buckets[key].add(hit)
    return buckets
