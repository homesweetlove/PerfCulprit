"""Evaluate all flags of a configuration for a user."""
from flags.bucket import in_rollout
from flags.rules import cached_rule, matches


def active_flags(config, user):
    """Names of the flags that are on for this user, in configuration order."""
    active = []
    for name, flag in config.items():
        if not flag["enabled"]:
            continue
        clauses = cached_rule(flag["rule"])
        if matches(clauses, user) and in_rollout(name, user["id"], flag["percent"]):
            active.append(name)
    return active


def usage(config, users):
    """Number of users per flag."""
    counts = dict.fromkeys(config, 0)
    for user in users:
        for name in active_flags(config, user):
            counts[name] += 1
    return counts
