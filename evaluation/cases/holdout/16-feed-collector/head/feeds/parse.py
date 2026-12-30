"""Parse the line based feed format."""


def parse_entry(name, line):
    """Split ``2024-05-01 Title`` into (date, feed name, title)."""
    date, _, title = line.partition(" ")
    return date, name, title.strip()


def parse_feed(name, text):
    """Entries of one feed, blank lines are skipped."""
    return [parse_entry(name, line) for line in text.split("\n") if line.strip()]


def newest(entries, count):
    """The latest entries, ties are ordered by feed and title."""
    return sorted(entries, reverse=True)[:count]
