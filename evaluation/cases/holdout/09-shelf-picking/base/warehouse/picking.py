"""Turn order lines into pick instructions."""
from warehouse.stock import places_for


def pick_line(records, article, wanted):
    picks = []
    for record in places_for(records, article):
        if wanted == 0:
            break
        take = min(wanted, record.count)
        if take:
            picks.append((record.place(), article, take))
            wanted -= take
    return picks, wanted


def plan(records, order_lines):
    picks = []
    missing = {}
    for article, wanted in order_lines:
        found, rest = pick_line(records, article, wanted)
        picks.extend(found)
        if rest > 0:
            missing[article] = missing.get(article, 0) + rest
    picks.sort()
    return picks, missing
