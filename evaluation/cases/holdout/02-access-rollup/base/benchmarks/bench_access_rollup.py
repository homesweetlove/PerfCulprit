import random

from rollup.report import rollup


def _lines(count):
    rng = random.Random(7)
    paths = ["/", "/shop/cart", "/shop/item/17", "/blog/post", "/api/v1/users", "/static/app.js"]
    lines = ["# generated"]
    for index in range(count):
        hour = index * 24 // count
        lines.append(
            f"10.0.{rng.randrange(4)}.{rng.randrange(200)} 2024-05-01T{hour:02d}:{rng.randrange(60):02d}:00 "
            f'"{rng.choice(["GET", "GET", "POST"])} {rng.choice(paths)} HTTP/1.1" '
            f"{rng.choice([200, 200, 200, 304, 404, 500])} {rng.randrange(90000)}\n"
        )
    return lines


LINES = _lines(4000)


def bench_access_rollup():
    return rollup(LINES)
