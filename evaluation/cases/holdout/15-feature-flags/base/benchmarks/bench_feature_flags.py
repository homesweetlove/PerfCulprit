import random

from flags.service import usage

CONFIG = {
    "new-checkout": {"enabled": True, "rule": "country in de,at,ch & plan = pro", "percent": 50},
    "dark-mode": {"enabled": True, "rule": "client in web,ios", "percent": 100},
    "beta-search": {"enabled": True, "rule": "plan in pro,team & client = web", "percent": 20},
    "old-export": {"enabled": False, "rule": "plan = free", "percent": 100},
    "tips": {"enabled": True, "rule": "plan = free & country in de,fr,us", "percent": 75},
    "fast-sync": {"enabled": True, "rule": "client = ios", "percent": 10},
}


def _users(count):
    rng = random.Random(16)
    return [
        {
            "id": index,
            "country": rng.choice(["de", "at", "fr", "us"]),
            "plan": rng.choice(["free", "pro", "team"]),
            "client": rng.choice(["web", "ios", "android"]),
        }
        for index in range(count)
    ]


USERS = _users(1500)


def bench_feature_flags():
    return usage(CONFIG, USERS)
