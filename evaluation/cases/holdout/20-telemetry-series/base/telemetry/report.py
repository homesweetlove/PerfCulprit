"""Summary of one recording."""
from telemetry.series import load_series
from telemetry.stats import crossings, largest_step, mean_and_deviation


def fmt(value):
    return "%.4f" % value


def summarise(raw):
    values = load_series(raw)
    mean, deviation = mean_and_deviation(values)
    return {
        "samples": len(values),
        "mean": fmt(mean),
        "deviation": fmt(deviation),
        "low": fmt(min(values)),
        "high": fmt(max(values)),
        "step": fmt(largest_step(values)),
        "alarms": crossings(values, mean + 2 * deviation),
    }
