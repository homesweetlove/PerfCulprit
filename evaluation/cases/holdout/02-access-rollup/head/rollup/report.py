"""Render the aggregated buckets."""
from rollup.aggregate import aggregate
from rollup.parser import parse_lines


DEFAULT_TITLE = "Access rollup"


def header(title: str, count: int) -> str:
    """First line of the report."""
    return f"{title} ({count} groups)"


def rollup(lines, title: str = DEFAULT_TITLE) -> list[str]:
    """Return the report as a list of lines."""
    buckets = aggregate(parse_lines(lines))
    out = [header(title, len(buckets))]
    for (hour, name), bucket in sorted(buckets.items()):
        out.append(
            f"{hour}:00 {name:<10} {bucket.hits:>6} {bucket.errors:>4} "
            f"{bucket.size:>10} {len(bucket.clients):>5}"
        )
    return out
