import random

from outline.render import outline, outline_text

WORDS = "the parser reads every block and keeps the order of items in the file so users' notes stay well-formed".split()


def _document(sections):
    rng = random.Random(5)
    parts = ["# Handbook"]
    for index in range(sections):
        parts.append("#" * rng.randint(2, 4) + f" Section {rng.randrange(40)}: {rng.choice(WORDS)} & more")
        for _ in range(rng.randint(8, 16)):
            parts.append(" ".join(rng.choice(WORDS) for _ in range(rng.randint(8, 18))))
        if index % 5 == 0:
            parts += ["```", "# not a heading", "```"]
    return "\n".join(parts)


DOCUMENT = _document(130)


def bench_markdown_outline():
    return len(outline(DOCUMENT)), outline_text(DOCUMENT, 2)
