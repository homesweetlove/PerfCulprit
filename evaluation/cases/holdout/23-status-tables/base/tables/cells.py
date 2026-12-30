"""Format single cells."""


def cell_text(value):
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.2f}"
    return str(value)


def pad(text, width, right):
    if right:
        return text.rjust(width)
    else:
        return text.ljust(width)
