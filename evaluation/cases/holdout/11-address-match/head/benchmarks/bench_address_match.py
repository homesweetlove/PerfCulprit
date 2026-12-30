import random

from matching.match import best_match, explain

WORDS = ["Mill", "Church", "Station", "Park", "River", "North", "Old", "St.", "Rd", "Ave", "Sq.", "Court"]


def _block(rng, lines):
    return ", ".join(f"{rng.randrange(200)} {rng.choice(WORDS)} {rng.choice(WORDS)}" for _ in range(lines))


def _typos(rng, text, count):
    letters = list(text)
    for _ in range(count):
        letters[rng.randrange(len(letters))] = rng.choice("aeiou")
    return "".join(letters)


_rng = random.Random(31)
CANDIDATES = [_block(_rng, 20) for _ in range(3)]
QUERY = _typos(_rng, CANDIDATES[1], 25)


def bench_address_match():
    result = best_match(QUERY, CANDIDATES)
    return result, explain(QUERY[:20], result)
