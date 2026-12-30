import random

from words.stats import summary

rng = random.Random(3)
VOCAB = ["".join(rng.choice("abcdefghijklmnop") for _ in range(rng.randrange(2, 9))) for _ in range(3000)]
TEXT = " ".join(rng.choice(VOCAB) for _ in range(12000))


def bench_words():
    return summary(TEXT)
