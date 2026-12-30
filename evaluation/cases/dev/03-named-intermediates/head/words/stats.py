"""Word statistics."""
import re

STOP = frozenset("a an and are as at be by for from in is it of on or that the to was with".split())
WORD = re.compile(r"[a-z']+")


def tokenize(text):
    return WORD.findall(text.lower())


def keep(word: str) -> bool:
    """Skip short and common words."""
    return len(word) > 2 and word not in STOP


def count(words):
    table = {}
    for word in words:
        if keep(word):
            table[word] = table.get(word, 0) + 1
    return table


def top(table, n=10):
    return sorted(table.items(), key=lambda kv: (-kv[1], kv[0]))[:n]


def summary(text):
    words = tokenize(text)
    table = count(words)
    return top(table)
