"""Render the aggregated buckets."""
from rollup.aggregate import aggregate
from rollup.parser import parse_lines


def header(title, count):
    return "%s (%d groups)" % (title, count)


def rollup(lines, title="Access rollup"):
    buckets = aggregate(parse_lines(lines))
    out = [header(title, len(buckets))]
    for (hour, name), bucket in sorted(buckets.items()):
        out.append(
            f"{hour}:00 {name:<10} {bucket.hits:>6} {bucket.errors:>4} "
            f"{bucket.size:>10} {len(bucket.clients):>5}"
        )
    return out
