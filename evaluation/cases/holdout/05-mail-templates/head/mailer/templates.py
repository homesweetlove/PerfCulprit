"""Template sources and the template compiler."""
import re

TOKEN = re.compile(r"\{\{\s*(\w+)(?:\|(\w+))?\s*\}\}")
FILTERS = {"upper": str.upper, "title": str.title, None: str}

GREETINGS = {
    "de": "Hallo",
    "en": "Hello",
    "es": "Hola",
    "fr": "Bonjour",
}


def language(locale):
    """``en_GB`` and ``EN-us`` both become ``en``."""
    return re.split("[-_]", locale, maxsplit=1)[0].lower()


def load_source(name, locale):
    greeting = GREETINGS[language(locale)]
    body = "\n".join(
        f"{index}. {{{{ product }}}} for {{{{ first|title }}}} from {{{{ city|upper }}}}"
        for index in range(12)
    )
    return f"[{name}] {greeting} {{{{ first|title }}}} {{{{ last }}}},\n{body}\n"


def compile_template(source):
    """Turn a source into a list of literal strings and (field, filter) pairs."""
    parts = []
    position = 0
    for match in TOKEN.finditer(source):
        if match.start() > position:
            parts.append(source[position:match.start()])
        parts.append((match.group(1), FILTERS[match.group(2)]))
        position = match.end()
    parts.append(source[position:])
    return parts
