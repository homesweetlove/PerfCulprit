"""Cache of compiled templates."""
from mailer.templates import compile_template, load_source


def cache_key(name, locale):
    """Readable key, also used in debug output."""
    return f"{name}/{locale}"


class TemplateCache:
    """Compile each template once and hand out the compiled parts."""

    def __init__(self):
        self._compiled = {}
        self.misses = 0

    def __len__(self):
        return len(self._compiled)

    def get(self, name, locale):
        key = cache_key(name, locale)
        template = self._compiled.get(key)
        if template is None:
            self.misses += 1
            template = compile_template(load_source(name, locale))
            self._compiled[key] = template
        return template
