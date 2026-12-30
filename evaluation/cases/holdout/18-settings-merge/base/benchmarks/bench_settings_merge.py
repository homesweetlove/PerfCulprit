import random

from settings.merge import dump, merge


def _layer(seed, entries):
    rng = random.Random(seed)
    lines = ["# layer %d" % seed]
    for section in ("server", "storage", "mail", "logging"):
        lines.append(f"[{section}]")
        for _ in range(entries):
            value = rng.choice(["yes", "no", '"quoted text"', str(rng.randrange(9999))])
            lines.append(f"  Option_{rng.randrange(60)} = {value}")
            if rng.random() < 0.2:
                lines.append("; comment")
    return "\n".join(lines)


LAYERS = [_layer(seed, 700) for seed in range(4)]


def bench_settings_merge():
    settings = merge(LAYERS)
    return dump(settings)
