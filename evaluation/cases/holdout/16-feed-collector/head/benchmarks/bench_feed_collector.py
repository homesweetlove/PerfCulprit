import random

from feeds.client import FeedClient
from feeds.pipeline import collect_sync


def _documents(feeds, entries):
    rng = random.Random(2)
    documents = {}
    for index in range(feeds):
        lines = [
            f"2024-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d} Release {rng.randrange(100)}.{rng.randrange(10)}"
            for _ in range(entries)
        ]
        documents[f"feed-{index}"] = "\n\n".join(lines)
    return documents


DOCUMENTS = _documents(6, 150)


def bench_feed_collector():
    client = FeedClient(DOCUMENTS)
    return collect_sync(client, sorted(DOCUMENTS), 12), client.requests
