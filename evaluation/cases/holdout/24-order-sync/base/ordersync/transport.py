"""Transports, the in-memory one stands in for the remote side."""
import json


class TransportError(Exception):
    pass


class MemoryTransport:
    def __init__(self):
        self.stored = {}

    def send(self, body):
        try:
            order = json.loads(body)
        except ValueError:
            raise TransportError("bad request")
        self.stored[order["id"]] = order
        return {"id": order["id"], "lines": len(order["lines"])}
