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
    counts = {}
    for _, _, severity, _ in important(lines):
        if severity not in counts:
            counts[severity] = 0
        counts[severity] += 1
    return sorted(counts.items())


def render(longest):
    lines = []
    for host in sorted(longest):
        lines.append(host + ": " + str(longest[host]) + " s")
    return lines
