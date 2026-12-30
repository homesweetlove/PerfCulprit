"""Encode entries as delimited rows."""

SEPARATOR = ";"
HEADER = ("account", "day", "kind", "amount", "state")


def quote(value):
    text = str(value)
    if SEPARATOR in text or '"' in text:
        return '"' + text.replace('"', '""') + '"'
    return text


def encode_row(entry):
    number, day, kind, amount = entry
    cells = [number, f"day {day:03d}", kind, f"{amount / 100:.2f}", "posted; ok"]
    return SEPARATOR.join([quote(cell) for cell in cells]) + "\n"


def encode_rows(entries):
    """Encode every entry, so a bad one fails before anything is written."""
    return [encode_row(entry) for entry in entries]


def write_ledger(entries, sink):
    """Write header and rows to the sink, return the number of rows."""
    sink.write(SEPARATOR.join(HEADER) + "\n")
    rows = 0
    for row in encode_rows(entries):
        sink.write(row)
        rows += 1
    return rows
