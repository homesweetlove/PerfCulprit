"""Fetch, parse and merge."""
import asyncio

from feeds.client import FeedError
from feeds.parse import newest, parse_feed


async def fetch_all(client, names):
    """Return the feed texts in the order of the names."""
    texts = []
    for name in names:
        try:
            texts.append(await client.fetch(name))
        except FeedError as error:
            raise FeedError(f"{name}: {error}") from error
    return texts


async def collect(client, names, count=10):
    texts = await fetch_all(client, names)
    entries = []
    for name, text in zip(names, texts):
        entries.extend(parse_feed(name, text))
    return newest(entries, count)


def collect_sync(client, names, count=10):
    return asyncio.run(collect(client, names, count))
