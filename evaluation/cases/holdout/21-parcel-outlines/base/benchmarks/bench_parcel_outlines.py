import math
import random

from parcels.survey import evaluate, largest


def _parcels(count):
    rng = random.Random(19)
    parcels = []
    for index in range(count):
        cx, cy = rng.uniform(-50, 50), rng.uniform(-50, 50)
        points = []
        corners = rng.randint(30, 60)
        for corner in range(corners):
            angle = 2 * math.pi * corner / corners
            radius = rng.uniform(15, 40)
            point = (cx + radius * math.cos(angle), cy + radius * math.sin(angle))
            points.extend([point] * rng.choice([1, 1, 2]))
        parcels.append((f"P{index:03d}", points))
    return parcels


PARCELS = _parcels(60)


def bench_parcel_outlines():
    rows = evaluate(PARCELS, (3.0, 4.0))
    return rows, largest(rows)
