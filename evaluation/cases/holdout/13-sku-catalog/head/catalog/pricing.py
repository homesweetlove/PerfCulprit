"""Volume prices for baskets."""


def check_tiers(tiers):
    """Raise ValueError unless the minimum counts are strictly increasing."""
    minimums = [minimum for minimum, _ in tiers]
    if not minimums or minimums != sorted(set(minimums)):
        raise ValueError(f"bad price tiers: {tiers!r}")


def unit_price(article, count):
    """Price of the highest tier that the count reaches."""
    price = article.tiers[0][1]
    for minimum, tier_price in article.tiers:
        if count < minimum:
            break
        price = tier_price
    return price


def price_basket(catalog, basket):
    total = 0
    unknown = []
    for code, count in basket:
        article = catalog.lookup(code)
        if article is None:
            unknown.append(code)
            continue
        total += unit_price(article, count) * count
    return total, unknown


def format_total(total):
    """Format integer cents, for example ``EUR 12.05``."""
    euros, cents = divmod(total, 100)
    return f"EUR {euros}.{cents:02d}"
