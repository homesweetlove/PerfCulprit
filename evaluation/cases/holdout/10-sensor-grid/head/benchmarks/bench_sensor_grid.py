import random

from spatial.coverage import coverage, lonely


def _points(count):
    rng = random.Random(77)
    return [(f"s{index:04d}", rng.uniform(0, 1000), rng.uniform(0, 1000)) for index in range(count)]


POINTS = _points(900)


def bench_sensor_grid():
    cover = coverage(POINTS, 40.0)
    return sum(len(others) for others in cover.values()), lonely(cover), cover["s0007"]
