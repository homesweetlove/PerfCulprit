"""Printable pick sheet."""


def sheet(picks, missing):
    """Lines for the printer, missing articles at the end."""
    lines = [f"{place}  {article} x {take}" for place, article, take in picks]
    lines.extend(f"MISSING {article} x {missing[article]}" for article in sorted(missing))
    return lines
