"""Polygon helpers, points are (x, y) tuples."""
import math


def area(points):
    total = 0.0
    x0, y0 = points[-1]
    for x1, y1 in points:
        total += x0 * y1 - x1 * y0
        x0, y0 = x1, y1
    return abs(total) / 2


def perimeter(points):
    total = 0.0
    x0, y0 = points[-1]
    for x1, y1 in points:
        total += math.hypot(x1 - x0, y1 - y0)
        x0, y0 = x1, y1
    return total


def drop_duplicates(points, tolerance=1e-6):
    kept = []
    for p in points:
        if kept and abs(p[0] - kept[-1][0]) <= tolerance and abs(p[1] - kept[-1][1]) <= tolerance:
            continue
        kept.append(p)
    return kept


def drop_collinear(points, tolerance=1e-9):
    kept = []
    n = len(points)
    for i in range(n):
        ax, ay = points[i - 1]
        bx, by = points[i]
        cx, cy = points[(i + 1) % n]
        if abs((bx - ax) * (cy - ay) - (by - ay) * (cx - ax)) > tolerance:
            kept.append((bx, by))
    return kept


def contains(points, x, y):
    inside = False
    x0, y0 = points[-1]
    for x1, y1 in points:
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
            inside = not inside
        x0, y0 = x1, y1
    return inside
