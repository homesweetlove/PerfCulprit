"""Measurements of an outline, points are (x, y) tuples."""
import math


def area(points):
    """Area from the shoelace formula."""
    total = 0.0
    x0, y0 = points[-1]
    for x1, y1 in points:
        total += x0 * y1 - x1 * y0
        x0, y0 = x1, y1
    return abs(total) / 2


def perimeter(points):
    """Length of the closed outline."""
    total = 0.0
    x0, y0 = points[-1]
    for x1, y1 in points:
        total += math.hypot(x1 - x0, y1 - y0)
        x0, y0 = x1, y1
    return total


def contains(points, x, y):
    """True when the position is inside the outline (even-odd rule)."""
    inside = False
    x0, y0 = points[-1]
    for x1, y1 in points:
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
            inside = not inside
        x0, y0 = x1, y1
    return inside
