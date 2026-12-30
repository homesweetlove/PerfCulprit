"""Undirected weighted road graph."""


class RoadGraph:
    def __init__(self):
        self._roads = {}

    def add_road(self, a, b, minutes):
        self._roads.setdefault(a, []).append((b, minutes))
        self._roads.setdefault(b, []).append((a, minutes))

    def neighbours(self, node):
        return self._roads.get(node, ())

    def nodes(self):
        """All known crossings, in the order they were added."""
        return list(self._roads)

    def __len__(self):
        return len(self._roads)

    def __contains__(self, node):
        return node in self._roads
