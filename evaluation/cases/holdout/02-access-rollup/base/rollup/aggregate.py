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


def section(path):
    parts = path.split("/", 2)
    return parts[1] or "root"


def aggregate(hits):
    b = {}
    for h in hits:
        k = (h.hour, section(h.path))
        if k not in b:
            b[k] = Bucket()
        b[k].add(h)
    return b
