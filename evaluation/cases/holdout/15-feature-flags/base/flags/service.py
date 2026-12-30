"""Evaluate all flags of a configuration for a user."""
from flags.bucket import in_rollout
from flags.rules import matches, parse_rule


def active_flags(config, user):
    active = []
    for name, flag in config.items():
        if not flag["enabled"]:
            continue
        clauses = parse_rule(flag["rule"])
        if matches(clauses, user) and in_rollout(name, user["id"], flag["percent"]):
            active.append(name)
    return active


def usage(config, users):
    counts = {}
    for name in config:
        counts[name] = 0
    for user in users:
        for name in active_flags(config, user):
            counts[name] += 1
    return counts
