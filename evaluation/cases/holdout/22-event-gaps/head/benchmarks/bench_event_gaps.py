import random
from datetime import datetime, timedelta

from eventlog.gaps import longest_gaps, render, severities


def _lines(count):
    rng = random.Random(500)
    now = datetime(2024, 5, 1)
    lines = []
    for _ in range(count):
        now += timedelta(seconds=rng.randint(0, 40))
        severity = rng.choice(["info", "info", "debug", "notice", "info", "Warning", "error"])
        lines.append(f"{now:%Y-%m-%d %H:%M:%S} node{rng.randrange(12)} [{severity}]: unit {rng.randrange(80)} changed\n")
    return lines


LINES = _lines(3500)


def bench_event_gaps():
    return render(longest_gaps(LINES)), severities(LINES)
