"""Which sensors watch each other."""
from spatial.query import build, within


def coverage(points, radius):
    index = build(points, radius)
    result = {}
    for name, x, y in points:
        names = within(index, x, y, radius)
        result[name] = [other for other in names if other != name]
    return result


def lonely(cover):
    """Sensors that no other sensor can see."""
    return sorted(name for name, others in cover.items() if not others)
