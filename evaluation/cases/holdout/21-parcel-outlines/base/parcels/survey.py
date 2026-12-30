"""Evaluate a survey with many parcels."""
from parcels.geometry import area, contains, drop_collinear, drop_duplicates, perimeter


def clean(points):
    return drop_collinear(drop_duplicates(points))


def evaluate(parcels, marker):
    rows = []
    for name, points in parcels:
        outline = clean(points)
        rows.append(
            (
                name,
                len(outline),
                round(area(outline), 3),
                round(perimeter(outline), 3),
                contains(outline, marker[0], marker[1]),
            )
        )
    return rows


def largest(rows):
    best = rows[0]
    for row in rows:
        if row[2] > best[2]:
            best = row
    return best[0]
