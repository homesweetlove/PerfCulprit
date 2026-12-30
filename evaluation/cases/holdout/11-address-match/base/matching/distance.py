"""Edit distance between two strings."""


def edit_distance(left, right):
    """Number of insertions, deletions and replacements."""
    if len(left) < len(right):
        left, right = right, left
    previous = list(range(len(right) + 1))
    for row, a in enumerate(left, 1):
        current = [row]
        for column, b in enumerate(right, 1):
            cost = previous[column - 1] + (a != b)
            other = min(previous[column], current[-1]) + 1
            current.append(cost if cost < other else other)
        previous = current
    return previous[-1]


def similarity(left, right):
    longest = max(len(left), len(right))
    if longest == 0:
        return 1.0
    return 1.0 - edit_distance(left, right) / longest
