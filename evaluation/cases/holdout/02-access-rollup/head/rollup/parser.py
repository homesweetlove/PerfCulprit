"""Parse the compact access log format.

One line looks like::

    10.0.0.1 2024-05-01T10:00:00 "GET /shop HTTP/1.1" 200 512
"""
from collections import namedtuple
from typing import Iterable, Iterator

Hit = namedtuple("Hit", "hour client method path status size")


def _split_quoted(line: str) -> tuple[str, str, str]:
    """Split a line into the part before, inside and after the quotes."""
    before, _, tail = line.partition(' "')
    request, _, after = tail.partition('" ')
    return before, request, after


def parse_line(line: str) -> Hit:
    """Parse one log line, raise ValueError if it is malformed."""
    before, request, after = _split_quoted(line)
    client, stamp = before.split(" ", 1)
    method, path = request.split(" ")[:2]
    status, size = after.split()
    return Hit(stamp[11:13], client, method, path, int(status), int(size))


def parse_lines(lines: Iterable[str]) -> Iterator[Hit]:
    """Yield a hit for every line that is neither blank nor a comment."""
    for line in lines:
        line = line.rstrip()
        if line and not line.startswith("#"):
            yield parse_line(line)
