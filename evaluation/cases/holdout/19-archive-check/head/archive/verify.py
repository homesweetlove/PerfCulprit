"""Check every member of an archive."""
import struct
import zlib

from archive.blocks import iter_blocks
from archive.settings import MAGIC


def verify(stream):
    """Return [(name, size, ok), ...]."""
    if stream.read(len(MAGIC)) != MAGIC:
        raise ValueError("not an archive")
    result = []
    while True:
        header = stream.read(9)
        if not header:
            return result
        name_size, size, expected = struct.unpack(">BII", header)
        name = stream.read(name_size).decode("utf-8")
        checksum = 0
        for block in iter_blocks(stream, size):
            checksum = zlib.crc32(block, checksum)
        result.append((name, size, checksum == expected))


def failures(result):
    """Names of the damaged members."""
    return [name for name, _, ok in result if not ok]


def summary(result):
    """One line for the console."""
    broken = failures(result)
    if not broken:
        return f"{len(result)} members ok"
    return f"{len(broken)} of {len(result)} members damaged, first: {broken[0]}"
