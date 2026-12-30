"""Parse the compact access log format."""
from collections import namedtuple

Hit = namedtuple("Hit", "hour client method path status size")


def _split(line):
    head, _, tail = line.partition(' "')
    request, _, rest = tail.partition('" ')
    return head, request, rest


def parse_line(line):
    head, request, rest = _split(line)
    client, stamp = head.split(" ", 1)
    method, path = request.split(" ")[:2]
    status, size = rest.split()
    return Hit(stamp[11:13], client, method, path, int(status), int(size))


def parse_lines(lines):
    for line in lines:
        line = line.rstrip()
        if line and not line.startswith("#"):
            yield parse_line(line)
