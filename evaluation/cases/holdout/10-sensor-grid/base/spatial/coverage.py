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
    names = []
    for name, others in cover.items():
        if len(others) == 0:
            names.append(name)
    return sorted(names)
