"""Transports, the in-memory one stands in for the remote side."""
import json


class TransportError(Exception):
    """The remote side did not accept the request."""


class MemoryTransport:
    def __init__(self):
        self.stored = {}

    def send(self, body):
        try:
            order = json.loads(body)
        except ValueError as error:
            raise TransportError(f"bad request: {error}") from error
        self.stored[order["id"]] = order
        return {"id": order["id"], "lines": len(order["lines"])}
