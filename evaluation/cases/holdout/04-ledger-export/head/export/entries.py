"""Derive ledger entries from account seeds."""

KINDS = ("debit", "credit", "fee", "refund")


def iter_entries(accounts, days):
    """Yield one entry per account and day, nothing is kept."""
    for day in range(days):
        for number, seed in accounts:
            amount = (seed * (day + 3)) % 98765
            yield number, day, KINDS[(seed + day) % 4], amount


def entry_count(accounts, days):
    """Number of entries iter_entries will produce."""
    return len(accounts) * days
