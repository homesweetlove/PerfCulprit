"""Evaluate a survey with many parcels."""
from parcels.clean import clean_outline
from parcels.measure import area, contains, perimeter


def evaluate(parcels, marker):
    """Return (name, corners, area, perimeter, marker inside) per parcel."""
    rows = []
    for name, points in parcels:
        outline = clean_outline(points)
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
    """Name of the parcel with the largest area."""
    return max(rows, key=lambda row: row[2])[0]
