"""Feed client with a simulated network delay."""
import asyncio


class FeedError(Exception):
    """A feed could not be loaded."""


class FeedClient:
    def __init__(self, documents, latency=0.003):
        self._documents = documents
        self._latency = latency
        self.requests = 0

    async def fetch(self, name):
        self.requests += 1
        await asyncio.sleep(self._latency)
        if name not in self._documents:
            raise FeedError("404 not found")
        return self._documents[name]
