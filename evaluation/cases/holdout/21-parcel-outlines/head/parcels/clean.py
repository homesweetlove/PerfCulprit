"""Remove points that do not change an outline."""


def drop_duplicates(points, tolerance=1e-6):
    """Drop points that repeat the one before."""
    kept = []
    for point in points:
        if kept and abs(point[0] - kept[-1][0]) <= tolerance and abs(point[1] - kept[-1][1]) <= tolerance:
            continue
        kept.append(point)
    return kept


def drop_collinear(points, tolerance=1e-9):
    """Drop points on the straight line between their neighbours."""
    kept = []
    count = len(points)
    for i in range(count):
        ax, ay = points[i - 1]
        bx, by = points[i]
        cx, cy = points[(i + 1) % count]
        if abs((bx - ax) * (cy - ay) - (by - ay) * (cx - ax)) > tolerance:
            kept.append((bx, by))
    return kept


def clean_outline(points):
    """Apply all cleaning steps."""
    return drop_collinear(drop_duplicates(points))
