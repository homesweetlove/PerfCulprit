import random

from mailer.campaign import run_campaign


def _recipients(count):
    rng = random.Random(99)
    regions = ["US", "GB", "CA", "AU", "DE", "AT", "CH", "FR", "BE", "ES", "MX", "AR", "LU"]
    people = []
    for index in range(count):
        language = rng.choice(["en", "de", "fr", "es", "EN", "De"])
        people.append(
            {
                "address": f"user{index}@example.org",
                "first": rng.choice(["ana", "bo", "chris", "dana"]),
                "last": rng.choice(["Moreau", "Smith", "Gruber"]),
                "city": rng.choice(["Lyon", "Graz", "Leeds"]),
                "product": rng.choice(["lamp", "chair", "desk"]),
                "locale": language + rng.choice("-_") + rng.choice(regions),
            }
        )
    return people


RECIPIENTS = _recipients(260)


def bench_mail_templates():
    total = 0
    for name in ("spring_sale", "order_reminder", "newsletter"):
        messages = run_campaign(name, RECIPIENTS)
        total += sum(len(text) + len(title) for _, title, text in messages)
    return total, messages[17]
