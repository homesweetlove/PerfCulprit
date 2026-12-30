import random

from tables.status import status_mail


def _services():
    rng = random.Random(6)
    return {
        name: [
            (f"{name}-{index:02d}.example.net", rng.uniform(1, 900), rng.choice([None, 0, 3, 17]), rng.random() * 8)
            for index in range(70)
        ]
        for name in ("auth", "billing", "search", "storage")
    }


SERVICES = _services()


def bench_status_tables():
    return status_mail(SERVICES)
