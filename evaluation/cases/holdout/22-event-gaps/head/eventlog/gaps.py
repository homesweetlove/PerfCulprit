"""Longest pause between serious lines per host."""
from eventlog.records import important
from eventlog.stamps import parse_stamp, seconds_between


def longest_gaps(lines):
    last = {}
    longest = {}
    for text, host, _, _ in important(lines):
        stamp = parse_stamp(text)
        if host in last:
            gap = seconds_between(last[host], stamp)
            if gap > longest.get(host, -1):
                longest[host] = gap
        last[host] = stamp
    return longest


def severities(lines):
    """Number of serious lines per severity, sorted by name."""
    counts = {}
    for _, _, severity, _ in important(lines):
        counts[severity] = counts.get(severity, 0) + 1
    return sorted(counts.items())


def render(longest):
    """One line per host in alphabetical order."""
    return [f"{host}: {longest[host]} s" for host in sorted(longest)]
