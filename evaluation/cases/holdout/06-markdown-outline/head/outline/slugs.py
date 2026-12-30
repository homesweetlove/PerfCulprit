"""GitHub style anchors."""
import re

DROP = re.compile(r"[^a-z0-9 -]")


def slugify(title):
    """Lower case, drop punctuation, spaces become dashes."""
    return DROP.sub("", title.lower()).replace(" ", "-")


def unique_slug(title, seen):
    slug = slugify(title)
    if slug not in seen:
        seen[slug] = 0
        return slug
    seen[slug] += 1
    return f"{slug}-{seen[slug]}"
