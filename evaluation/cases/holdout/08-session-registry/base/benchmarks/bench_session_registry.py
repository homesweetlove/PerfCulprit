import random

from sessions.service import visit


def _visits(count):
    rng = random.Random(23)
    names = ["lamp", "desk", "chair", "shelf", "rug", "clock", "vase", "mirror"]
    return [
        (
            f"user{rng.randrange(500)}",
            [rng.choice(["/", "/shop/lamps", "/shop/desks/oak", "/help"]) for _ in range(220)],
            [(name, rng.randint(5, 300), rng.randint(1, 4)) for name in rng.sample(names, 4)],
        )
        for _ in range(count)
    ]


VISITS = _visits(25)


def bench_session_registry():
    checksum = 0
    for user, pages, items in VISITS:
        text = visit(user, pages, items)
        checksum = (checksum * 131 + len(text) + ord(text[-1])) % 1000003
    return checksum
