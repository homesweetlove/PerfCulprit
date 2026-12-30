"""Queries on top of the grid."""
from spatial.grid import GridIndex


def bounding_box(points):
    """Return (min x, min y, max x, max y) of the points."""
    xs = [x for _, x, _ in points]
    ys = [y for _, _, y in points]
    return min(xs), min(ys), max(xs), max(ys)


def build(points, cell):
    """Create a grid index that holds all points."""
    index = GridIndex(cell)
    for name, x, y in points:
        index.insert(name, x, y)
    return index


def within(index, x, y, radius):
    """Names of the points within radius, nearest first."""
    if radius > index.cell:
        raise ValueError(f"radius {radius} is larger than a grid cell ({index.cell})")
    limit = radius * radius
    found = []
    for name, px, py in index.candidates(x, y):
        distance = (px - x) ** 2 + (py - y) ** 2
        if distance <= limit:
            found.append((distance, name))
    found.sort()
    return [name for _, name in found]
