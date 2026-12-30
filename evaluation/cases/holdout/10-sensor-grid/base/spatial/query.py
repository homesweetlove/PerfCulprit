"""Queries on top of the grid."""
from spatial.grid import GridIndex


def build(points, cell):
    index = GridIndex(cell)
    for name, x, y in points:
        index.insert(name, x, y)
    return index


def within(index, x, y, radius):
    """Names of the points within radius, nearest first."""
    if radius > index.cell:
        raise ValueError("radius is larger than a grid cell")
    limit = radius * radius
    found = []
    for name, px, py in index.candidates(x, y):
        distance = (px - x) ** 2 + (py - y) ** 2
        if distance <= limit:
            found.append((distance, name))
    found.sort()
    return [name for _, name in found]
