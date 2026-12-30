"""Render the outline."""
from outline.scanner import scan
from outline.slugs import unique_slug


def reading_minutes(words):
    if words > 0:
        minutes = words // 200
        if minutes < 1:
            return 1
        else:
            return minutes
    else:
        return 0


def outline(text, max_level=3):
    seen = {}
    lines = []
    for level, title, words in scan(text):
        slug = unique_slug(title, seen)
        if level <= max_level:
            indent = "  " * (level - 1)
            lines.append("{}- [{}](#{}) ({} min)".format(indent, title, slug, reading_minutes(words)))
    return lines


def outline_text(text, max_level=3):
    result = ""
    for line in outline(text, max_level):
        result = result + line + "\n"
    return result
