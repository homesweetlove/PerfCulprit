from shop.inventory import report

KINDS = ["a", "b", "c", "d"]
ITEMS = [{"id": i, "kind": KINDS[i % 4], "cost": i % 97 + 1, "tags": ["x", "y"], "box": {"w": 1, "h": 2}} for i in range(1200)]


def bench_report():
    return report(ITEMS)
