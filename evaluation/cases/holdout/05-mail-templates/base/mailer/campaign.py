"""Render a campaign for a list of recipients."""
from mailer.cache import TemplateCache


def subject(name):
    words = name.split("_")
    return " ".join([word.capitalize() for word in words])


def render(template, fields):
    out = []
    for part in template:
        if isinstance(part, str):
            out.append(part)
        else:
            field, convert = part
            out.append(convert(fields[field]))
    return "".join(out)


def run_campaign(name, recipients):
    cache = TemplateCache()
    messages = []
    for person in recipients:
        template = cache.get(name, person["locale"])
        messages.append((person["address"], subject(name), render(template, person)))
    return messages
