"""Shortest path search."""
import heapq


class NoRoute(Exception):
    pass


def shortest_path(graph, start, target):
    """Return (minutes, nodes) of the fastest path from start to target."""
    best = {start: 0}
    previous = {}
    settled = set()
    queue = [(0, start)]
    while queue:
        minutes, node = heapq.heappop(queue)
        if node == target:
            path = [node]
            while node != start:
                node = previous[node]
                path.append(node)
            return minutes, path[::-1]
        if node in settled:
            continue
        settled.add(node)
        for other, cost in graph.neighbours(node):
            candidate = minutes + cost
            if candidate < best.get(other, float("inf")):
                best[other] = candidate
                previous[other] = node
                heapq.heappush(queue, (candidate, other))
    raise NoRoute(f"{start} -> {target}")
