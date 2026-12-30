"""Printable pick sheet."""


def sheet(picks, missing):
    lines = []
    for place, article, take in picks:
        lines.append("%s  %s x %d" % (place, article, take))
    for article in sorted(missing):
        lines.append("MISSING %s x %d" % (article, missing[article]))
    return lines
