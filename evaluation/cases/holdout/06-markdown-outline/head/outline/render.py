"""Render the outline."""
from outline.scanner import scan
from outline.slugs import unique_slug

WORDS_PER_MINUTE = 200


def reading_minutes(words):
    if words <= 0:
        return 0
    return max(1, words // WORDS_PER_MINUTE)


def outline(text, max_level=3):
    seen = {}
    lines = []
    for level, title, words in scan(text):
        slug = unique_slug(title, seen)
        if level <= max_level:
            indent = "  " * (level - 1)
            lines.append(f"{indent}- [{title}](#{slug}) ({reading_minutes(words)} min)")
    return lines


def outline_text(text, max_level=3):
    """The outline as one string with a trailing newline per entry."""
    result = ""
    for entry in outline(text, max_level):
        result = result + entry + "\n"
    return result
