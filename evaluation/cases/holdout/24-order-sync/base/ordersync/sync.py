"""Synchronise a list of orders."""
import json

from ordersync.retry import with_retry


def to_body(order):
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
    total = 0
    for receipt in receipts:
        total += receipt["lines"]
    return total
