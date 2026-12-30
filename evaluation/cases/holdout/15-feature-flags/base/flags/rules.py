"""Parse and evaluate flag rules such as ``country in de,at & plan = pro``."""
from functools import lru_cache


@lru_cache(maxsize=128)
def parse_rule(text):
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
