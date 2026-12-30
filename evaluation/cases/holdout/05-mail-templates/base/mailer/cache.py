"""Cache of compiled templates."""
from mailer.templates import compile_template, language, load_source


def cache_key(name, locale):
    return name, language(locale)


class TemplateCache:
    def __init__(self):
        self._compiled = {}
        self.misses = 0

    def get(self, name, locale):
        key = cache_key(name, locale)
        template = self._compiled.get(key)
        if template is None:
            self.misses += 1
            template = compile_template(load_source(name, locale))
            self._compiled[key] = template
        return template
