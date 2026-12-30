import random

from billing.models import Invoice, LineItem
from billing.render import render_invoice


def _invoices(count):
    rng = random.Random(41)
    invoices = []
    for number in range(count):
        invoice = Invoice(f"2024-{number:05d}", f"Customer {rng.randrange(900)}")
        for _ in range(rng.randint(8, 24)):
            invoice.add(
                LineItem(
                    sku=f"SKU-{rng.randrange(9999):04d}",
                    description=rng.choice(["Hex bolt", "Cable tie, black, pack of 100", "Desk lamp"]),
                    quantity=rng.randint(1, 60),
                    unit_cents=rng.randint(15, 250000),
                    discount_bp=rng.choice([0, 250, 500, 1250]),
                    tax_code=rng.choice(["standard", "standard", "reduced", "zero"]),
                )
            )
        invoices.append(invoice)
    return invoices


INVOICES = _invoices(120)


def bench_invoice_totals():
    size = 0
    checksum = 0
    for invoice in INVOICES:
        text = render_invoice(invoice)
        size += len(text)
        checksum = (checksum * 31 + sum(map(ord, text[-12:]))) % 1000003
    return size, checksum
