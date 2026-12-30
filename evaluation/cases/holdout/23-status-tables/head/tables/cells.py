"""Format single cells."""


def cell_text(value):
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.2f}"
    return str(value)


def pad(text, width, right):
    """Fill up a cell with blanks, numbers are aligned to the right."""
    return text.rjust(width) if right else text.ljust(width)
