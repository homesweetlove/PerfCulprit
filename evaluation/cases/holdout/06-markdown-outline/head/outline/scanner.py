"""Find headings and count words, ignoring fenced code."""
import re

HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*$")
WORD = re.compile(r"[A-Za-z][A-Za-z'-]*")


def scan(text):
    """Return a list of [level, title, words below the heading]."""
    headings = []
    fenced = False
    for line in text.split("\n"):
        if line.startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        match = HEADING.match(line)
        if match:
            headings.append([len(match.group(1)), match.group(2), 0])
        elif headings:
            headings[-1][2] += len(WORD.findall(line))
    return headings
