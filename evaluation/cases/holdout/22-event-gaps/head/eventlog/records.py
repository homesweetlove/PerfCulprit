"""Split log lines into records."""

# In rising order of severity.
IMPORTANT = ("warning", "error", "critical")


def split_line(line):
    """Return (stamp text, host, severity, message)."""
    date, time, host, severity, message = line.split(" ", 4)
    return date + " " + time, host, severity.strip("[]:").lower(), message.strip()


def important(lines):
    """Yield (stamp text, host, severity, message) of the serious lines."""
    for line in lines:
        record = split_line(line)
        if record[2] in IMPORTANT:
            yield record
