"""Render a campaign for a list of recipients."""
from mailer.cache import TemplateCache


def subject(name):
    """Subject line from the template name: ``spring_sale`` -> ``Spring Sale``."""
    return " ".join([word.capitalize() for word in name.split("_")])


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
    """Return (address, subject, body) for every recipient."""
    cache = TemplateCache()
    messages = []
    for person in recipients:
        template = cache.get(name, person["locale"])
        messages.append((person["address"], subject(name), render(template, person)))
    return messages
