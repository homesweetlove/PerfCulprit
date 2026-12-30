"""Turn order lines into pick instructions."""
from warehouse.stock import index_by_article


def pick_line(index, article, wanted):
    """Pick one order line, return the picks and the uncovered rest."""
    picks = []
    for record in index.get(article, ()):
        if wanted == 0:
            break
        take = min(wanted, record.count)
        if take:
            picks.append((record.place(), article, take))
            wanted -= take
    return picks, wanted


def plan(records, order_lines):
    """Return the sorted picks and the missing count per article."""
    index = index_by_article(records)
    picks = []
    missing = {}
    for article, wanted in order_lines:
        found, rest = pick_line(index, article, wanted)
        picks.extend(found)
        if rest > 0:
            missing[article] = missing.get(article, 0) + rest
    picks.sort()
    return picks, missing
