"""Word statistics."""
import re

STOP = frozenset("a an and are as at be by for from in is it of on or that the to was with".split())
WORD = re.compile(r"[a-z']+")


def tokenize(text):
    return WORD.findall(text.lower())


def keep(word: str) -> bool:
    """Skip short and common words."""
    return word not in STOP and len(word) > 2


def count(words):
    totals: dict[str, int] = {}
    for word in words:
        if keep(word):
            totals[word] = totals.get(word, 0) + 1
    return totals


def top(table, n=10):
    return sorted(table.items(), key=lambda kv: (-kv[1], kv[0]))[:n]


def summary(text):
    return top(count(tokenize(text)))
