"""Totals of one invoice, in integer cents."""
from billing.tax import tax_cents


def net_cents(item):
    """Net amount of a line after its discount, rounded half up."""
    gross = item.quantity * item.unit_cents
    if not item.discount_bp:
        return gross
    return gross - (gross * item.discount_bp + 5000) // 10000


def invoice_totals(invoice):
    net = 0
    taxes = {}
    for item in invoice.items:
        amount = net_cents(item)
        net += amount
        taxes[item.tax_code] = taxes.get(item.tax_code, 0) + tax_cents(amount, item.tax_code)
    tax = sum(taxes.values())
    return {"net": net, "tax": tax, "taxes": taxes, "gross": net + tax}
