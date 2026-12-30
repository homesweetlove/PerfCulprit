"""Plan a trip that visits several stops in order."""
from routes.search import NoRoute, shortest_path


def plan_trip(graph, stops):
    total = 0
    legs = []
    for start, target in zip(stops, stops[1:]):
        minutes, path = shortest_path(graph, start, target)
        total += minutes
        legs.append(path)
    return total, legs


def describe(total, legs):
    hops = 0
    for leg in legs:
        hops = hops + len(leg) - 1
    return "%d min, %d legs, %d hops" % (total, len(legs), hops)


def try_plan(graph, stops):
    try:
        return plan_trip(graph, stops)
    except NoRoute:
        return None
