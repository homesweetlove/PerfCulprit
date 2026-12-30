"""Edit distance between two strings."""


def edit_distance(left, right):
    """Number of insertions, deletions and replacements."""
    if len(left) < len(right):
        left, right = right, left
    previous = list(range(len(right) + 1))
    table = [previous]
    for row, a in enumerate(left, 1):
        current = [row]
        table.append(current)
        for column, b in enumerate(right, 1):
            cost = previous[column - 1] + (a != b)
            other = min(previous[column], current[-1]) + 1
            current.append(cost if cost < other else other)
        previous = current
    return table[-1][-1]


def similarity(left, right):
    """1.0 for equal strings, 0.0 for nothing in common."""
    longest = max(len(left), len(right))
    if longest == 0:
        return 1.0
    return 1.0 - edit_distance(left, right) / longest
