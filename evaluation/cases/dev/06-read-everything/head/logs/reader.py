"""Log reader."""
from collections import deque

RECENT = {}


def read(path):
    with open(path) as stream:
        lines = stream.readlines()
    return [line.rstrip("\n") for line in lines]


def parse(line):
    """Level and message."""
    level, _, message = line.partition(" ")
    return level, message


def errors(path):
    total = 0
    for line in read(path):
        level, message = parse(line)
        if level == "ERROR":
            total += len(message)
    return total


def window(values, size=50):
    queue = deque()
    peaks = 0
    for value in values:
        queue.append(value)
        if len(queue) > size:
            queue.popleft()
        peaks += value == max(queue)
    return peaks


def remember(key, value):
    RECENT[key] = value
    while len(RECENT) > 100:
        RECENT.pop(next(iter(RECENT)))


def job(path, run):
    result = errors(path), window(range(120))
    remember(run, str(result) * 100)
    return result
