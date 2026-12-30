import random

from ordersync.sync import sync, total_lines
from ordersync.transport import MemoryTransport


def _orders(count):
    rng = random.Random(88)
    return [
        {
            "id": 7000 + index,
            "customer": f"c{rng.randrange(300)}",
            "lines": [
                (f"SKU{rng.randrange(900)}", rng.randint(1, 5), rng.randint(99, 9999))
                for _ in range(rng.randint(1, 9))
            ],
        }
        for index in range(count)
    ]


ORDERS = _orders(200)


def bench_order_sync():
    transport = MemoryTransport()
    receipts = sync(ORDERS, transport)
    return total_lines(receipts), len(transport.stored)
