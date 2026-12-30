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
        return list(self._roads.keys())

    def __contains__(self, node):
        return node in self._roads
