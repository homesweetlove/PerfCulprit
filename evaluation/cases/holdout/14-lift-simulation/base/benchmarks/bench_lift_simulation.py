import random

from simulation.lifts import describe, run


def _calls(count):
    rng = random.Random(55)
    return [(rng.randrange(count * 11), rng.randrange(20), rng.randrange(20)) for _ in range(count)]


CALLS = _calls(700)


def bench_lift_simulation():
    return describe(run(CALLS, 5))
