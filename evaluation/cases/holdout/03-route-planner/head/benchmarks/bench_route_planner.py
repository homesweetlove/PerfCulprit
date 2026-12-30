import random

from routes.graph import RoadGraph
from routes.planner import describe, try_plan


def _city(size):
    rng = random.Random(12)
    graph = RoadGraph()
    for x in range(size):
        for y in range(size):
            if x + 1 < size:
                graph.add_road((x, y), (x + 1, y), rng.randint(2, 9))
            if y + 1 < size:
                graph.add_road((x, y), (x, y + 1), rng.randint(2, 9))
    return graph


def _trips(size, count):
    rng = random.Random(13)
    trips = []
    for _ in range(count):
        x, y = rng.randrange(4, size - 4), rng.randrange(4, size - 4)
        stops = [(x, y)]
        for _ in range(4):
            x += rng.randint(-6, 6)
            y += rng.randint(-6, 6)
            x, y = min(max(x, 0), size - 1), min(max(y, 0), size - 1)
            stops.append((x, y))
        trips.append(stops)
    return trips


CITY = _city(22)
TRIPS = _trips(22, 8)


def bench_route_planner():
    results = []
    for stops in TRIPS:
        total, legs = try_plan(CITY, stops)
        results.append((total, describe(total, legs)))
    return results
