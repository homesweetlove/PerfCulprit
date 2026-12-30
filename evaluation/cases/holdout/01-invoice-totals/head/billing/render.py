"""Plain text rendering of invoices."""
from billing.totals import invoice_totals, net_cents


def money(cents: int) -> str:
    """Format integer cents with thousands separators."""
    return f"{cents // 100:,}.{cents % 100:02d}"


def render_line(item):
    return (
        f"{item.sku:<12}{item.description[:28]:<30}{item.quantity:>5}"
        f"{money(item.unit_cents):>14}{money(net_cents(item)):>14}"
    )


def render_invoice(invoice):
    totals = invoice_totals(invoice)
    lines = [f"Invoice {invoice.number} for {invoice.customer}"]
    for item in invoice.items:
        lines.append(render_line(item))
    for code in sorted(totals["taxes"]):
        lines.append(f"tax {code:<10}{money(totals['taxes'][code]):>14}")
    lines.append(f"total {money(totals['gross']):>18}")
    return "\n".join(lines)
