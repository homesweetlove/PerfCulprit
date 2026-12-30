"""Encode entries as delimited rows."""

SEPARATOR = ";"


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
    for entry in entries:
        yield encode_row(entry)


def write_ledger(entries, sink):
    sink.write(SEPARATOR.join(["account", "day", "kind", "amount", "state"]) + "\n")
    rows = 0
    for row in encode_rows(entries):
        sink.write(row)
        rows += 1
    return rows
