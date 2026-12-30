"""Parse the line based feed format."""


def parse_feed(name, text):
    entries = []
    for line in text.split("\n"):
        if line.strip() == "":
            continue
        date, _, title = line.partition(" ")
        entries.append((date, name, title.strip()))
    return entries


def newest(entries, count):
    ordered = sorted(entries, key=lambda entry: (entry[0], entry[1], entry[2]), reverse=True)
    return ordered[:count]
