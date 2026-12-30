"""Read INI text."""


def unquote(value):
    """Drop one pair of double quotes around a value."""
    if len(value) >= 2 and value[0] == value[-1] == '"':
        return value[1:-1]
    return value


def read(text):
    """Return {section: {key: value}}."""
    sections = {}
    current = None
    for line in text.splitlines():
        line = line.strip()
        if not line or line[0] in "#;":
            continue
        if line[0] == "[":
            current = sections.setdefault(line[1:-1].strip(), {})
            continue
        key, _, value = line.partition("=")
        current[key.strip().lower()] = unquote(value.strip())
    return sections
