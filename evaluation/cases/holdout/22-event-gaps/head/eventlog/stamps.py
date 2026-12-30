"""Time stamps of log lines."""
from datetime import datetime

FORMATS = ("%Y-%m-%d %H:%M:%S", "%d.%m.%Y %H:%M:%S")


def parse_stamp(text):
    """Parse ``2024-05-01 10:22:33`` or ``01.05.2024 10:22:33``."""
    for pattern in FORMATS:
        try:
            return datetime.strptime(text, pattern)
        except ValueError:
            continue
    raise ValueError(f"unknown time stamp {text!r}")


def seconds_between(first, second):
    delta = second - first
    return int(delta.total_seconds())
