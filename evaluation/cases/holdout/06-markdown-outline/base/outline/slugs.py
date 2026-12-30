"""GitHub style anchors."""
import re

DROP = re.compile(r"[^a-z0-9 -]")


def slugify(title):
    return DROP.sub("", title.lower()).replace(" ", "-")


def unique_slug(title, seen):
    slug = slugify(title)
    if slug in seen:
        seen[slug] = seen[slug] + 1
        result = "{}-{}".format(slug, seen[slug])
    else:
        seen[slug] = 0
        result = slug
    return result
