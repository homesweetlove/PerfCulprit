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
    """One line summary of a planned trip."""
    hops = sum(len(leg) - 1 for leg in legs)
    return f"{total} min, {len(legs)} legs, {hops} hops"


def missing_stops(graph, stops):
    """Stops that are not part of the road network at all."""
    return [stop for stop in stops if stop not in graph]


def try_plan(graph, stops):
    """Like plan_trip, but return None when a leg has no route."""
    try:
        return plan_trip(graph, stops)
    except NoRoute:
        return None
