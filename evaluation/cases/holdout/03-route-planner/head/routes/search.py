"""Shortest path search."""
import heapq


class NoRoute(Exception):
    """Raised when two stops are not connected."""


def shortest_path(graph, start, target):
    """Return (minutes, nodes) of the fastest path from start to target."""
    best = {start: 0}
    previous = {}
    settled = set()
    queue = [(0, start)]
    while queue:
        minutes, node = heapq.heappop(queue)
        if node in settled:
            continue
        settled.add(node)
        for other, cost in graph.neighbours(node):
            candidate = minutes + cost
            if candidate < best.get(other, float("inf")):
                best[other] = candidate
                previous[other] = node
                heapq.heappush(queue, (candidate, other))
    if target not in best:
        raise NoRoute(f"{start} -> {target}")
    path = [target]
    while path[-1] != start:
        path.append(previous[path[-1]])
    path.reverse()
    return best[target], path
