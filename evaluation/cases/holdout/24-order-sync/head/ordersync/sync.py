"""Synchronise a list of orders."""
import json

from ordersync.retry import with_retry


def to_body(order):
    """JSON request body for one order."""
    lines = [
        {"sku": sku, "count": count, "cents": cents, "sum": count * cents}
        for sku, count, cents in order["lines"]
    ]
    body = {"id": order["id"], "customer": order["customer"], "lines": lines}
    return json.dumps(body, sort_keys=True)


def sync(orders, transport):
    receipts = []
    for order in orders:
        receipts.append(with_retry(transport.send, to_body(order)))
    return receipts


def total_lines(receipts):
    """Number of order lines the remote side has confirmed."""
    return sum(receipt["lines"] for receipt in receipts)
