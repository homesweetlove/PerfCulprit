"""Parse and evaluate flag rules such as ``country in de,at & plan = pro``."""

_PARSED = {}


def cached_rule(text):
    """Parsed form of a rule, parsed on first use and kept for the process."""
    try:
        return _PARSED[text]
    except KeyError:
        clauses = _PARSED[text] = parse_rule(text)
        return clauses


def parse_rule(text):
    """Turn a rule into ((field, allowed values), ...)."""
    clauses = []
    for part in text.split("&"):
        field, operator, value = part.split(None, 2)
        if operator == "in":
            clauses.append((field, frozenset(value.strip().split(","))))
        else:
            clauses.append((field, frozenset([value.strip()])))
    return tuple(clauses)


def matches(clauses, user):
    for field, allowed in clauses:
        if user.get(field) not in allowed:
            return False
    return True
