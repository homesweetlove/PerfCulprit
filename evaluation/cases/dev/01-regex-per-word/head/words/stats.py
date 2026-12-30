"""Word statistics for reports."""
import re

STOP = frozenset("a an and are as at be by for from in is it of on or that the to was with".split())
WORD = re.compile(r"[a-z']+")


def tokenize(text):
    return WORD.findall(text.lower())


def keep(word):
    pattern = re.compile(r"^(?!(?:%s)$).{3,}$" % "|".join(sorted(STOP)))
    return bool(pattern.match(word))


def count(words):
    table = {}
    for word in words:
        if keep(word):
            table[word] = table.get(word, 0) + 1
    return table


def top(table, n=10):
    ranked = sorted(table.items(), key=lambda item: (-item[1], item[0]))
    return ranked[:n]


def summary(text):
    return top(count(tokenize(text)))
