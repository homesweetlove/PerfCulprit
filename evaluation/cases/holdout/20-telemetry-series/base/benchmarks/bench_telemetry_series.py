import math
import random

from telemetry.report import summarise
from telemetry.series import dump_series


def _recording(samples):
    rng = random.Random(404)
    return dump_series([20 + 5 * math.sin(index / 90) + rng.gauss(0, 1.5) for index in range(samples)])


RAW = _recording(30000)


def bench_telemetry_series():
    return summarise(RAW)
