"""Time stamps of log lines."""
from datetime import datetime


def parse_stamp(text):
    """Parse ``2024-05-01 10:22:33``."""
    return datetime.fromisoformat(text)


def seconds_between(first, second):
    delta = second - first
    return int(delta.total_seconds())
