"""Running statistics."""
import math


def mean_and_deviation(values):
    """Mean and population standard deviation (Welford's method, one pass)."""
    count = 0
    mean = 0.0
    spread = 0.0
    for value in values:
        count += 1
        delta = value - mean
        mean += delta / count
        spread += delta * (value - mean)
    return mean, math.sqrt(spread / count) if count else 0.0


def largest_step(values):
    """Largest change between two neighbouring samples."""
    largest = 0.0
    last = values[0]
    for value in values:
        step = value - last if value > last else last - value
        if step > largest:
            largest = step
        last = value
    return largest


def crossings(values, limit):
    """How often the signal rises above the limit."""
    total = 0
    above = True
    for value in values:
        now = value > limit
        if now and not above:
            total += 1
        above = now
    return total
